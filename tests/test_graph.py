import argparse
import json
import os
from unittest.mock import patch

from ork import graph
from tests.test_store import Base


class ProjectGraph(Base):
    def source(self, root, path, content):
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
        return file

    def test_go_and_nuxt_share_an_endpoint_with_line_evidence(self):
        api = self.source(
            self.api,
            "services/orders/router.go",
            'package orders\nv1 := r.Group("/api/v1")\n'
            'v1.GET("/orders/:id", show)\nv1.POST("/orders/:id", update)\n'
            'db, err := sql.Open("postgres", dsn)\n'
            'db.Query("SELECT id FROM orders WHERE id = $1", id)\n',
        )
        ui = self.source(
            self.ui,
            "pages/order.vue",
            '<script setup lang="ts">\n'
            "const order = await $fetch<Order>(`/api/v1/orders/${id}?token=hidden`)\n"
            'await axios.post("/api/v1/orders/42", body)\n'
            "await useFetch(`/api/v1/orders/${route.params.id}/items`)\n</script>",
        )
        before = (api.read_bytes(), ui.read_bytes(), self.s.db.total_changes)
        report = graph.inspect_projects(self.s, endpoint="GET /api/v1/orders/{order}")
        self.assertFalse(report["truncated"])
        self.assertTrue(report["limitations"])
        nodes = {n["id"]: n for n in report["nodes"]}
        self.assertEqual(
            {n["kind"] for n in nodes.values()}, {"project", "service", "endpoint", "database"}
        )
        for edge in report["edges"]:
            self.assertIn(edge["source"], nodes)
            self.assertIn(edge["target"], nodes)
            self.assertGreater(edge["line"], 0)
            self.assertTrue(edge["path"])
            self.assertIn(edge["project"], ("api", "ui"))
        (definition,) = report["impact"]["definitions"]
        (caller,) = report["impact"]["callers"]
        self.assertEqual(definition["target"], caller["target"])
        self.assertEqual(nodes[definition["source"]]["name"], "orders")
        self.assertEqual(
            (definition["project"], definition["path"], definition["line"]),
            ("api", "services/orders/router.go", 3),
        )
        self.assertEqual(
            (caller["project"], caller["path"], caller["line"]), ("ui", "pages/order.vue", 2)
        )
        self.assertEqual(
            {
                (nodes[e["target"]]["name"], e["line"])
                for e in report["edges"]
                if e["kind"] == "uses"
            },
            {("postgres", 5), ("orders", 6)},
        )
        self.assertNotIn("hidden", json.dumps(report))
        self.assertEqual(before, (api.read_bytes(), ui.read_bytes(), self.s.db.total_changes))

    def test_laravel_and_typescript_methods_and_concrete_paths(self):
        self.source(
            self.api,
            "routes/api.php",
            "<?php\nRoute::prefix('v2')->group(function () {\n"
            "    Route::patch('orders/{order}', [Controller::class, 'save']);\n"
            "});\nRoute::get('/health', 'check');\n"
            "DB::connection('billing')->table('invoices')->get();",
        )
        self.source(
            self.ui,
            "client.ts",
            "fetch('/v2/orders/42', {\n method: 'PATCH'\n});\n"
            "axios.patch(`https://api.example.test/v2/orders/${orderId}#edit`, body);\n"
            "axios.get('/v2/orders/42');\n$fetch('/health');\n",
        )
        result = graph.inspect_projects(self.s, endpoint="PATCH /v2/orders/:id")
        self.assertEqual([d["line"] for d in result["impact"]["definitions"]], [3])
        self.assertEqual([c["line"] for c in result["impact"]["callers"]], [1, 4])
        self.assertEqual(
            {n["name"] for n in result["nodes"] if n["kind"] == "database"},
            {"billing", "invoices"},
        )
        health = graph.inspect_projects(self.s, endpoint="/health")["impact"]
        self.assertEqual([d["line"] for d in health["definitions"]], [5])
        self.assertEqual([c["line"] for c in health["callers"]], [6])
        concrete = graph.inspect_projects(self.s, endpoint="PATCH /v2/orders/73")["impact"]
        self.assertEqual([c["line"] for c in concrete["callers"]], [4])
        self.assertEqual([d["line"] for d in concrete["definitions"]], [3])

    def test_folder_sources_and_nested_options(self):
        folder = self.ui.parent / "web"
        folder.mkdir()
        self.s.register("web", folder, no_git=True)
        self.source(
            self.api,
            "router.go",
            'router.HandleFunc("/users/{id}", edit).Methods("PUT")\n'
            'http.Get("https://example.invalid/other")\n'
            'router.GET("/users/" + suffix, edit)\n',
        )
        self.source(
            folder,
            "apps/mobile/api.ts",
            'axios({url: `${baseURL}/users/${uid}`, method: "put"})\n'
            'useFetch<User>("/users/7", { headers: {x: "a"}, method: "PUT" })\n'
            'fetch("/users/7", {method: verb})\n'
            'fetch("/users/" + uid)\n'
            '$axios.$get("/users/10")\n'
            'fetch("/users/11", config)\n',
        )
        result = graph.inspect_projects(self.s, ["api", "web"], endpoint="PUT /users/{user}")
        self.assertEqual([e["line"] for e in result["impact"]["callers"]], [1, 2])
        self.assertEqual([e["line"] for e in result["impact"]["definitions"]], [1])
        self.assertEqual([e["line"] for e in result["edges"] if e["kind"] == "defines"], [1])
        self.assertEqual(
            [e["line"] for e in result["edges"] if e["kind"] == "calls" and e["project"] == "web"],
            [1, 2, 5],
        )

    def test_database_references_do_not_include_comments_or_query_values(self):
        self.source(
            self.api,
            "query.sql",
            "-- SELECT * FROM hidden\n"
            "SELECT * FROM sales.orders\nJOIN products ON products.id = orders.pid\n"
            "WHERE name = 'value';\n"
            "CREATE TABLE IF NOT EXISTS histories (id integer);",
        )
        self.source(self.api, "data.php", "<?php\n# DB::table('hidden');\nDB::table('prices');")
        result = graph.inspect_projects(self.s)
        names = {n["id"]: n["name"] for n in result["nodes"]}
        self.assertEqual(
            {(names[e["target"]], e["line"]) for e in result["edges"] if e["kind"] == "uses"},
            {("sales.orders", 2), ("products", 3), ("prices", 3), ("histories", 5)},
        )
        self.assertNotIn("value", json.dumps(result))

    def test_command_selection_and_inactive_alias(self):
        parser = argparse.ArgumentParser(prog="ork")
        graph.add_commands(parser.add_subparsers(dest="cmd"))
        self.source(self.api, "main.go", 'http.HandleFunc("GET /ping", ping)')
        self.source(self.ui, "ping.ts", "axios.get('/ping')")
        args = parser.parse_args(["graph", "--project", "ui", "--endpoint", "/ping"])
        report = graph.handle(self.s, args)
        self.assertEqual(report["impact"]["definitions"], [])
        self.assertEqual([c["project"] for c in report["impact"]["callers"]], ["ui"])
        args = parser.parse_args(["graph", "--project", "ui", "--project", "api"])
        both = graph.handle(self.s, args)
        self.assertIsNone(both["impact"])
        self.assertEqual(both, graph.inspect_projects(self.s))
        self.assertEqual(len([e for e in both["edges"] if e["kind"] == "defines"]), 1)
        self.s.remove_project("api")
        self.assertEqual(graph.inspect_projects(self.s), report | {"impact": None})
        for projects in (["api"], [str(self.ui)], ["ui", "unknown"], "ui"):
            with self.subTest(projects=projects), self.assertRaises(ValueError):
                graph.inspect_projects(self.s, projects)
        for endpoint in ("", "GET", "url", "GET /../etc", "BAD /ping"):
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                graph.inspect_projects(self.s, endpoint=endpoint)

    def test_omits_secrets_comments_dependencies_and_special_files(self):
        secret = "fetch('/should-never-appear')"
        for name in (
            ".env",
            "config/db.php",
            "nuxt.config.ts",
            "secrets.ts",
            ".cache/code.ts",
            "vendor/code.ts",
            "node_modules/code.ts",
            "dist/app.js",
            "data.json",
            "README.md",
        ):
            self.source(self.ui, name, secret + "\nRoute::get('/should-never-appear', show);")
        self.source(
            self.ui,
            "client.ts",
            "// fetch('/comment')\n/*\naxios.post('/comment')\n*/\n"
            "const example = \"fetch('/string')\";\n"
            "fetch('https://user:password@host.invalid/private');\n"
            "fetch('/token/sensitive');\nfetch('/webhook/ghp_something');\n"
            "fetch('/ok?key=private#private', {headers: {Authorization: 'Bearer sensitive'}});\n",
        )
        self.source(
            self.api,
            "db.go",
            'sql.Open("postgres", "postgres://user:password@host.invalid/private")',
        )
        outside = self.source(self.ui.parent, "outside/code.ts", secret)
        self.source(self.ui, "nested/.git", "gitdir: ../outside")
        self.source(self.ui, "nested/other.ts", secret)
        (self.ui / "link.ts").symlink_to(outside)
        (self.ui / "links").symlink_to(outside.parent)
        os.link(outside, self.ui / "hard.ts")
        os.mkfifo(self.ui / "pipe.ts")
        (self.ui / "binary.ts").write_bytes(b"\0" + secret.encode())
        result = graph.inspect_projects(self.s)
        self.assertEqual(
            {n["name"] for n in result["nodes"] if n["kind"] == "endpoint"}, {"GET /ok"}
        )
        self.assertIn("postgres", json.dumps(result))
        for value in ("sensitive", "password", "private", "Bearer", "host.invalid", str(self.ui)):
            self.assertNotIn(value, json.dumps(result))

    def test_replaced_root_and_unavailable_project_do_not_hide_other_projects(self):
        outside = self.source(self.api.parent, "elsewhere/bad.go", 'r.GET("/outside", h)')
        self.api.rename(self.api.parent / "old")
        self.api.symlink_to(outside.parent)
        self.source(self.ui, "in.ts", "fetch('/inside')")
        for _ in range(2):
            result = graph.inspect_projects(self.s)
            self.assertTrue(result["truncated"])
            self.assertNotIn("outside", json.dumps(result))
            self.assertIn("GET /inside", json.dumps(result))
            self.api.unlink(missing_ok=True)

    def test_depth_limit_and_empty_scope(self):
        self.source(self.ui, "a/b/c.ts", "fetch('/deep')")
        self.assertEqual(graph.inspect_projects(self.s, [])["nodes"], [])
        with patch.object(graph, "MAX_DEPTH", 1):
            result = graph.inspect_projects(self.s)
        self.assertTrue(result["truncated"])
        self.assertEqual(result["omitted"], {"depth": 1})
        self.assertEqual(result["edges"], [])

    def test_limits_report_partial_results_without_dangling_edges(self):
        for n in range(3):
            self.source(self.ui, f"{n}.ts", f"fetch('/route{n}')")
        self.source(self.ui, "large.ts", " " * graph.MAX_FILE_BYTES + "fetch('/oversize')")
        result = graph.inspect_projects(self.s)
        self.assertTrue(result["truncated"])
        self.assertNotIn("oversize", json.dumps(result))
        self.assertEqual(result["omitted"]["file_bytes"], 1)
        for limit, value in (
            ("MAX_FILES", 1),
            ("MAX_ENTRIES", 1),
            ("MAX_EDGES", 2),
            ("MAX_PROJECTS", 1),
            ("MAX_BYTES", 12),
        ):
            with self.subTest(limit=limit), patch.object(graph, limit, value):
                result = graph.inspect_projects(self.s)
                self.assertTrue(result["truncated"])
                self.assertIn(limit.removeprefix("MAX_").lower(), result["omitted"])
                self.assertLessEqual(len(result["edges"]), 2)
                ids = {n["id"] for n in result["nodes"]}
                for edge in result["edges"]:
                    self.assertTrue({edge["source"], edge["target"]} <= ids)
