"""Offline unit tests for bibcli."""

import importlib.machinery
import importlib.util
import io
import json
import os
import stat
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import requests


def _load_bibcli():
    script_path = Path(__file__).resolve().parent.parent / "bibcli"
    loader = importlib.machinery.SourceFileLoader("bibcli_mod", str(script_path))
    spec = importlib.util.spec_from_loader("bibcli_mod", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


bibcli = _load_bibcli()


def _make_response(status_code=200, json_data=None, text="", headers=None, url="https://example.test/api"):
    r = requests.Response()
    r.status_code = status_code
    r.url = url
    if headers:
        r.headers.update(headers)
    if json_data is not None:
        r._content = json.dumps(json_data).encode("utf-8")
    else:
        r._content = text.encode("utf-8")
    return r


class TestCoreHelpers(unittest.TestCase):
    def test_gateway_lib_derives_subdomain_for_cpl(self):
        cfg = json.loads(json.dumps(bibcli.DEFAULT_CONFIG))
        name, lib = bibcli.resolve_lib(cfg, "cpl")
        self.assertEqual(name, "cpl")
        self.assertEqual(bibcli.gateway_lib(lib), "chipublib")
        # resolve_lib must not mutate config in place
        self.assertNotIn("name_key", cfg["libraries"]["cpl"])

    def test_gateway_lib_respects_explicit_slug(self):
        self.assertEqual(
            bibcli.gateway_lib({"host": "catalog.example.org", "slug": "mycustomlib"}),
            "mycustomlib",
        )

    def test_match_format_handles_underscore_codes_and_aliases(self):
        self.assertEqual(bibcli.match_format("BOARD_BK"), "BOARD_BK")
        self.assertEqual(bibcli.match_format("board-bk"), "BOARD_BK")
        self.assertEqual(bibcli.match_format("board-book"), "BOARD_BK")
        self.assertEqual(bibcli.match_format("GRAPHIC_NOVEL"), "GRAPHIC_NOVEL")
        self.assertEqual(bibcli.match_format("eaudiobook"), "EAUDIOBOOK")
        self.assertEqual(bibcli.match_format("e-audiobook"), "EAUDIOBOOK")
        with self.assertRaises(SystemExit):
            bibcli.match_format("not-a-format")

    def test_match_branch_exact_unique_ambiguous_empty_and_none(self):
        bl = [
            {"code": None, "name": None},
            {"code": "FRM", "name": "Fremont"},
            {"code": "SLZ", "name": "San Lorenzo"},
            {"code": "SLD", "name": "San Leandro"},
        ]
        self.assertEqual(bibcli.match_branch(bl, "frm"), "FRM")
        self.assertEqual(bibcli.match_branch(bl, "Fremont"), "FRM")
        self.assertEqual(bibcli.match_branch(bl, "frem"), "FRM")
        with self.assertRaises(SystemExit) as cm:
            bibcli.match_branch(bl, "san")
        self.assertIn("ambiguous", str(cm.exception))
        with self.assertRaises(SystemExit):
            bibcli.match_branch(bl, "   ")

    def test_extract_csrf_token_any_attribute_order(self):
        h1 = '<form><input type="hidden" name="authenticity_token" value="tok123" /></form>'
        h2 = "<form><input value='tok456' name='authenticity_token' type='hidden'></form>"
        self.assertEqual(bibcli._extract_csrf_token(h1), "tok123")
        self.assertEqual(bibcli._extract_csrf_token(h2), "tok456")
        self.assertIsNone(bibcli._extract_csrf_token("<form></form>"))

    def test_get_cookie_avoids_conflict_error(self):
        jar = requests.cookies.RequestsCookieJar()
        jar.set("bc_access_token", "parent_tok", domain=".bibliocommons.com")
        jar.set("bc_access_token", "host_tok", domain="aclibrary.bibliocommons.com")
        self.assertEqual(
            bibcli._get_cookie(jar, "bc_access_token", "aclibrary.bibliocommons.com"),
            "host_tok",
        )
        self.assertEqual(bibcli._get_cookie(jar, "bc_access_token"), "host_tok")
        self.assertIsNone(bibcli._get_cookie(jar, "missing"))

    def test_iso_blob_flexible_script_attributes(self):
        html = '<html><script data-iso-key="_0" type="application/json">{"ok":true}</script></html>'
        with mock.patch.object(bibcli, "get_json", return_value=_make_response(text=html)):
            self.assertEqual(bibcli.iso_blob("aclibrary.bibliocommons.com", "/v2/search"), {"ok": True})


class TestRetryBehavior(unittest.TestCase):
    def test_get_retries_500_and_respects_retry_after(self):
        sess = mock.Mock()
        sess.request.side_effect = [
            _make_response(429, headers={"Retry-After": "2"}),
            _make_response(500),
            _make_response(200, json_data={"ok": True}),
        ]
        with mock.patch.object(bibcli.time, "sleep") as sleep_mock:
            r = bibcli.request_with_retry(sess, "GET", "https://example.test", retries=3)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(sess.request.call_count, 3)
        self.assertEqual(sleep_mock.call_args_list[0][0][0], 2.0)

    def test_post_does_not_retry_500_but_retries_429(self):
        sess = mock.Mock()
        sess.request.return_value = _make_response(500)
        with mock.patch.object(bibcli.time, "sleep") as sleep_mock:
            r = bibcli.request_with_retry(sess, "POST", "https://example.test", retries=3)
        self.assertEqual(r.status_code, 500)
        self.assertEqual(sess.request.call_count, 1)
        sleep_mock.assert_not_called()

        sess2 = mock.Mock()
        sess2.request.side_effect = [_make_response(429), _make_response(200)]
        with mock.patch.object(bibcli.time, "sleep"):
            r2 = bibcli.request_with_retry(sess2, "POST", "https://example.test", retries=3)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(sess2.request.call_count, 2)


class TestConfigAndSessions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig_cfg = bibcli.CONFIG_PATH
        self.orig_sess = bibcli.SESSION_PATH
        bibcli.CONFIG_PATH = os.path.join(self.tmp.name, "libraries.json")
        bibcli.SESSION_PATH = os.path.join(self.tmp.name, "session.json")

    def tearDown(self):
        bibcli.CONFIG_PATH = self.orig_cfg
        bibcli.SESSION_PATH = self.orig_sess
        self.tmp.cleanup()

    def test_config_add_validates_and_sanitizes_host(self):
        with self.assertRaises(SystemExit):
            bibcli.main(["config", "add", "sjpl"])

        buf = io.StringIO()
        with redirect_stdout(buf):
            bibcli.main([
                "config", "add", "sjpl",
                "--host", "https://sjpl.bibliocommons.com/v2/search",
                "--slug", "sjpl_custom",
                "--display", "San Jose Public Library",
            ])
        cfg = bibcli.load_config()
        self.assertEqual(cfg["libraries"]["sjpl"]["host"], "sjpl.bibliocommons.com")
        self.assertEqual(cfg["libraries"]["sjpl"]["slug"], "sjpl_custom")

    def test_config_set_branch_and_remove(self):
        with redirect_stdout(io.StringIO()):
            bibcli.main(["config", "set-branch", "FRM", "--lib", "aclibrary"])
        cfg = bibcli.load_config()
        self.assertEqual(cfg["libraries"]["aclibrary"]["default_branch"], "FRM")

        with redirect_stdout(io.StringIO()):
            bibcli.main(["config", "set-branch", "none", "--lib", "aclibrary"])
        cfg = bibcli.load_config()
        self.assertNotIn("default_branch", cfg["libraries"]["aclibrary"])

        with redirect_stdout(io.StringIO()):
            bibcli.main(["config", "remove", "sfpl"])
        cfg = bibcli.load_config()
        self.assertNotIn("sfpl", cfg["libraries"])

    def test_load_config_malformed_json_raises_system_exit(self):
        with open(bibcli.CONFIG_PATH, "w") as fh:
            fh.write("{bad json")
        with self.assertRaises(SystemExit) as cm:
            bibcli.load_config()
        self.assertIn("invalid JSON", str(cm.exception))

    def test_save_sessions_tightens_existing_permissions(self):
        with open(bibcli.SESSION_PATH, "w") as fh:
            fh.write("{}")
        os.chmod(bibcli.SESSION_PATH, 0o644)
        bibcli._save_sessions({"aclibrary": {"access_token": "a", "session_id": "s"}})
        mode = stat.S_IMODE(os.stat(bibcli.SESSION_PATH).st_mode)
        self.assertEqual(mode, 0o600)


class TestCliAndCommands(unittest.TestCase):
    def test_global_flags_before_subcommand_preserved(self):
        captured = {}

        def fake_branches(lib):
            captured["lib"] = lib
            return [{"code": "MAIN", "name": "Main Library"}]

        buf = io.StringIO()
        with mock.patch.object(bibcli, "branches", side_effect=fake_branches), redirect_stdout(buf):
            bibcli.main(["--lib", "sfpl", "--pretty", "branches"])
        out = buf.getvalue()
        self.assertIn("\n  ", out)  # pretty-printed
        data = json.loads(out)
        self.assertEqual(data["library"], "sfpl")
        self.assertEqual(captured["lib"]["host"], "sfpl.bibliocommons.com")

    def test_branches_uses_limit_param(self):
        with mock.patch.object(bibcli, "iso_blob", return_value={"entities": {"libraries": {"1": {"branches": []}}}}) as m:
            bibcli.branches({"host": "aclibrary.bibliocommons.com"})
        params = m.call_args[0][2]
        self.assertEqual(params.get("limit"), 1)
        self.assertNotIn("size", params)

    def test_search_isolates_per_item_availability_error(self):
        blob = {
            "search": {
                "catalogSearch": {
                    "pagination": {"count": 2, "limit": 10, "page": 1, "pages": 1},
                    "results": [{"representative": "R1"}, {"representative": "R2"}],
                }
            },
            "entities": {
                "bibs": {
                    "R1": {"briefInfo": {"title": "Book One", "format": "BK"}},
                    "R2": {"briefInfo": {"title": "Book Two", "format": "BK"}},
                }
            },
        }

        def fake_avail(lib, rid):
            if rid == "R1":
                resp = _make_response(404, url="https://gateway.bibliocommons.com/...")
                raise requests.exceptions.HTTPError(response=resp)
            return {"status": "AVAILABLE", "total": 1, "available": 1, "held": 0, "copies": [], "digital": [], "digital_links": []}

        buf = io.StringIO()
        with (
            mock.patch.object(bibcli, "iso_blob", return_value=blob),
            mock.patch.object(bibcli, "availability", side_effect=fake_avail),
            redirect_stdout(buf),
        ):
            bibcli.main(["search", "test", "--lib", "cpl"])
        data = json.loads(buf.getvalue())
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["results"][0]["availability"]["error"], "HTTP 404")
        self.assertEqual(data["results"][1]["availability"]["status"], "AVAILABLE")

    def test_details_uses_gateway_slug_for_cpl(self):
        resp = _make_response(200, json_data={"entities": {"bibs": {"S1": {"briefInfo": {"title": "Dune"}}}}})
        with mock.patch.object(bibcli, "get_json", return_value=resp) as get_mock:
            buf = io.StringIO()
            with redirect_stdout(buf):
                bibcli.main(["details", "S1", "--lib", "cpl"])
        called_url = get_mock.call_args[0][0]
        self.assertIn("/v2/libraries/chipublib/bibs", called_url)

    def test_gateway_relogin_updates_account_id_and_skips_403_post_retry(self):
        tmp = tempfile.TemporaryDirectory()
        orig_sess = bibcli.SESSION_PATH
        bibcli.SESSION_PATH = os.path.join(tmp.name, "session.json")
        try:
            bibcli._save_sessions({
                "cpl": {"host": "chipublib.bibliocommons.com", "access_token": "old", "session_id": "s1", "account_id": 111}
            })
            _, lib = bibcli.resolve_lib(json.loads(json.dumps(bibcli.DEFAULT_CONFIG)), "cpl")

            calls = []

            def fake_req(sess, method, url, **kwargs):
                calls.append((method, url, kwargs))
                if len(calls) == 1:
                    return _make_response(401, url=url)
                return _make_response(200, json_data={"ok": True}, url=url)

            new_entry = {"host": "chipublib.bibliocommons.com", "access_token": "new", "session_id": "s2", "account_id": 222}
            with (
                mock.patch.object(bibcli, "request_with_retry", side_effect=fake_req),
                mock.patch.object(bibcli, "_login", return_value=new_entry),
            ):
                bibcli._gateway(lib, "POST", "/checkouts/renewal", json_body={"checkoutIds": ["1"]}, account_in="json")

            self.assertEqual(len(calls), 2)
            self.assertIn("/v2/libraries/chipublib/checkouts/renewal", calls[0][1])
            self.assertEqual(calls[0][2]["json"]["accountId"], 111)
            self.assertEqual(calls[1][2]["json"]["accountId"], 222)
            self.assertEqual(calls[1][2]["headers"]["X-Access-Token"], "new")

            # 403 on POST should NOT trigger re-login
            bibcli._save_sessions({"cpl": new_entry})
            with (
                mock.patch.object(bibcli, "request_with_retry", return_value=_make_response(403, url="https://x")) as req_m,
                mock.patch.object(bibcli, "_login") as login_m,
            ):
                with self.assertRaises(requests.exceptions.HTTPError):
                    bibcli._gateway(lib, "POST", "/holds", json_body={"metadataId": "X"}, account_in="json")
            self.assertEqual(req_m.call_count, 1)
            login_m.assert_not_called()
        finally:
            bibcli.SESSION_PATH = orig_sess
            tmp.cleanup()

    def test_hold_digital_no_branch_and_physical_uses_default_branch(self):
        cfg = json.loads(json.dumps(bibcli.DEFAULT_CONFIG))
        cfg["libraries"]["aclibrary"]["default_branch"] = "FRM"

        captured = []

        def fake_gw(lib, method, path, **kwargs):
            captured.append((method, path, kwargs))
            return _make_response(200, json_data={"placed": True})

        with (
            mock.patch.object(bibcli, "load_config", return_value=cfg),
            mock.patch.object(bibcli, "_gateway", side_effect=fake_gw),
            mock.patch.object(bibcli, "branches", return_value=[{"code": "FRM", "name": "Fremont"}]),
        ):
            # DIGITAL without --branch succeeds and omits branchId
            buf = io.StringIO()
            with redirect_stdout(buf):
                bibcli.main(["hold", "S163C2475461", "--material-type", "DIGITAL", "--lib", "aclibrary"])
            self.assertIsNone(json.loads(buf.getvalue())["pickup"])
            self.assertNotIn("branchId", captured[0][2]["json_body"]["materialParams"])

            # PHYSICAL without --branch uses per-library default_branch
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                bibcli.main(["hold", "S163C2272584", "--lib", "aclibrary"])
            self.assertEqual(json.loads(buf2.getvalue())["pickup"], "FRM")
            self.assertEqual(captured[1][2]["json_body"]["materialParams"]["branchId"], "FRM")

    def test_renew_and_cancel_accept_space_separated_ids_and_empty_delete_body(self):
        captured = []

        def fake_gw(lib, method, path, **kwargs):
            captured.append((method, path, kwargs))
            return _make_response(204 if method == "DELETE" else 200, text="" if method == "DELETE" else '{"ok":true}')

        with mock.patch.object(bibcli, "_gateway", side_effect=fake_gw):
            buf1 = io.StringIO()
            with redirect_stdout(buf1):
                bibcli.main(["renew", "1001", "1002,1003", "--lib", "aclibrary"])
            self.assertEqual(json.loads(buf1.getvalue())["renewed"], ["1001", "1002", "1003"])

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                bibcli.main(["cancel", "5001", "5002", "--lib", "aclibrary"])
            res2 = json.loads(buf2.getvalue())
            self.assertEqual(res2["cancelled"], ["5001", "5002"])
            self.assertIsNone(res2["response"])


class TestSearchExpansions(unittest.TestCase):
    def test_facet_matchers(self):
        self.assertEqual(bibcli.match_audience("children"), "juvenile")
        self.assertEqual(bibcli.match_audience("YA"), "teen")
        self.assertEqual(bibcli.match_audience("adult"), "adult")
        with self.assertRaises(SystemExit):
            bibcli.match_audience("unknown")

        self.assertEqual(bibcli.match_language("English"), "eng")
        self.assertEqual(bibcli.match_language("spa"), "spa")
        self.assertEqual(bibcli.match_language("jpn"), "jpn")
        with self.assertRaises(SystemExit):
            bibcli.match_language("zz")

        self.assertEqual(bibcli.match_fiction_type("non-fiction"), "NONFICTION")
        self.assertEqual(bibcli.match_fiction_type("fiction"), "FICTION")
        with self.assertRaises(SystemExit):
            bibcli.match_fiction_type("poetry")

    def test_search_exposes_manifestations_and_passes_facets_and_sort(self):
        blob = {
            "search": {
                "catalogSearch": {
                    "pagination": {"count": 1, "limit": 10, "page": 1, "pages": 1},
                    "results": [{"representative": "R1", "manifestations": ["R1", "R2"]}],
                }
            },
            "entities": {
                "bibs": {
                    "R1": {"briefInfo": {"title": "Dune", "format": "BK", "publicationDate": "2016", "isbns": ["111"]}},
                    "R2": {"briefInfo": {"title": "Dune", "format": "EBOOK", "superFormats": ["ELECTRONIC_FORMATS"], "isbns": ["222"]}},
                }
            },
        }
        buf = io.StringIO()
        with mock.patch.object(bibcli, "iso_blob", return_value=blob) as iso_m, redirect_stdout(buf):
            bibcli.main([
                "search", "dune", "--lib", "aclibrary", "--no-availability",
                "--sort", "published_date", "--audience", "adult",
                "--language", "english", "--fiction-type", "fiction",
                "--available", "online",
            ])
        params = iso_m.call_args[0][2]
        self.assertEqual(params["sort"], "published_date")
        self.assertEqual(params["f_AUDIENCE"], "adult")
        self.assertEqual(params["f_PRIMARY_LANGUAGE"], "eng")
        self.assertEqual(params["f_FICTION_TYPE"], "FICTION")
        self.assertEqual(params["f_STATUS"], "_online_")

        data = json.loads(buf.getvalue())
        self.assertIsNone(data["branch"])
        self.assertEqual(data["available"], "online")
        self.assertEqual(data["sort"], "published_date")
        self.assertEqual(data["language"], "eng")
        self.assertEqual(data["results"][0]["publication_date"], "2016")
        manifs = data["results"][0]["manifestations"]
        self.assertEqual([m["record_id"] for m in manifs], ["R1", "R2"])
        self.assertEqual(manifs[1]["format"], "EBOOK")

    def test_branch_and_available_conflict(self):
        with self.assertRaises(SystemExit) as cm:
            bibcli.main(["search", "dune", "--branch", "FRM", "--available", "online"])
        self.assertIn("cannot be used together", str(cm.exception))

    def test_multi_library_search_ranks_summary_and_isolates_errors(self):
        def fake_iso(host, path, params):
            if host.startswith("bpl"):
                raise requests.exceptions.Timeout("timed out")
            rid = "A1" if host.startswith("aclibrary") else "S1"
            return {
                "search": {
                    "catalogSearch": {
                        "pagination": {"count": 1, "limit": 1, "page": 1, "pages": 1},
                        "results": [{"representative": rid, "manifestations": [rid]}],
                    }
                },
                "entities": {"bibs": {rid: {"briefInfo": {"title": "Dune", "format": "BK"}}}},
            }

        def fake_avail(lib, rid):
            if rid == "A1":
                return {"status": "UNAVAILABLE", "total": 4, "available": 0, "held": 8, "holds_per_copy": 2.0, "copies": [], "digital": [], "digital_links": []}
            return {"status": "AVAILABLE", "total": 5, "available": 3, "held": 0, "holds_per_copy": 0.0, "copies": [], "digital": [], "digital_links": []}

        buf = io.StringIO()
        with (
            mock.patch.object(bibcli, "iso_blob", side_effect=fake_iso),
            mock.patch.object(bibcli, "availability", side_effect=fake_avail),
            redirect_stdout(buf),
        ):
            bibcli.main(["search", "dune", "--lib", "aclibrary,sfpl,bpl", "--size", "1"])
        data = json.loads(buf.getvalue())
        self.assertEqual(data["libraries"], ["aclibrary", "sfpl", "bpl"])
        self.assertEqual([s["library"] for s in data["summary"]], ["sfpl", "aclibrary", "bpl"])
        self.assertEqual(data["summary"][0]["available"], 3)
        self.assertEqual(data["summary"][1]["holds_per_copy"], 2.0)
        self.assertIn("timed out", data["summary"][2]["error"])
        self.assertIn("timed out", data["results_by_library"]["bpl"]["error"])

    def test_multi_library_rejects_branch_and_non_search_commands(self):
        with self.assertRaises(SystemExit):
            bibcli.main(["search", "dune", "--lib", "aclibrary,sfpl", "--branch", "FRM"])
        with self.assertRaises(SystemExit) as cm:
            bibcli.main(["branches", "--lib", "aclibrary,sfpl"])
        self.assertIn("only supported for `search`", str(cm.exception))

    def test_availability_computes_holds_per_copy(self):
        payload = {
            "availability": {"digitalFormats": [], "holdings": []},
            "entities": {
                "availabilities": {
                    "R1": {"status": "UNAVAILABLE", "totalCopies": 4, "availableCopies": 0, "heldCopies": 10}
                },
                "bibItems": {},
            },
        }
        with mock.patch.object(bibcli, "get_json", return_value=_make_response(200, json_data=payload)):
            res = bibcli.availability({"host": "aclibrary.bibliocommons.com"}, "R1")
        self.assertEqual(res["holds_per_copy"], 2.5)


if __name__ == "__main__":
    unittest.main()
