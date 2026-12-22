import unittest

from werkzeug.datastructures import MultiDict

from web_controls import UI, Node, Renderer


class WebControls(unittest.TestCase):
    def setUp(self):
        self.ui = UI(None)
        self.root = Node(None)
        self.view = Renderer(False)

    def test_readonly_firmware_hash(self):
        box = self.ui.ttk.Entry(self.root)
        box.insert(0, "SHA<256>")
        box.configure(state="readonly")
        self.assertIn(
            '<code class="readonly">SHA&lt;256&gt;</code>', self.view.node(self.root)
        )
        self.assertNotIn(box.id, self.view.fields)

    def test_dns_result_colors(self):
        tree = Node(self.root, "table", columns=("Success",), selectmode="none")
        tree.insert("", "end", values=("1/3",), tags=("fail",))
        tree.tag_configure("fail", foreground="#a03b18")
        self.assertIn('style="color:#a03b18"', self.view.node(self.root))
        tree.delete(*tree.get_children())
        tree.insert("", "end", values=("3/3",))
        self.assertNotIn("#a03b18", self.view.node(self.root))

    def test_rule_list(self):
        rules = self.ui.tk.Listbox(self.root)
        rules.insert("end", "First")
        rules.insert("end", "Second")
        html = self.view.node(self.root)
        self.assertIn("<th>Rule</th>", html)
        self.assertIn('aria-label="Select Second"', html)
        self.view.update(MultiDict({rules.id: "1"}))
        self.assertEqual(rules.get(rules.curselection()[0]), "Second")
        with self.assertRaises(ValueError):
            self.view.update(MultiDict({rules.id: ["0", "1"]}))

    def test_device_search(self):
        query = self.ui.field(self.root, "Find by name, IP or MAC")
        results = []
        query.trace_add("write", lambda: results.append(query.get()))
        self.assertIn("Search devices", self.view.node(self.root))
        self.view.update(MultiDict({next(iter(self.view.fields)): "Tablet"}))
        self.assertEqual(results, ["Tablet"])
