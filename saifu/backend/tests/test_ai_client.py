"""AI 客户端测试 —— 健壮 JSON 提取 + 关键语法 bug 回归。"""
import unittest

from services.ai_client import _extract_json, ServerAPIExhausted


class TestExtractJson(unittest.TestCase):
    def test_plain_array(self):
        self.assertEqual(_extract_json('[{"a":1}]'), [{"a": 1}])

    def test_prefix_and_markdown(self):
        txt = '好的，以下是：\n```json\n[{"name":"蓝桥杯"}]\n```'
        self.assertEqual(_extract_json(txt), [{"name": "蓝桥杯"}])

    def test_plain_object(self):
        self.assertEqual(_extract_json('{"summary":"hi"}'), {"summary": "hi"})

    def test_trailing_text(self):
        txt = '结果如下：\n[{"name":"A"},{"name":"B"}]\n希望对你有帮助'
        self.assertEqual(len(_extract_json(txt)), 2)

    def test_nested_and_strings_with_brackets(self):
        txt = '[{"name":"A","desc":"含 [括号] 和 {花括号} 的描述"}]'
        r = _extract_json(txt)
        self.assertEqual(r[0]["desc"], "含 [括号] 和 {花括号} 的描述")

    def test_garbage(self):
        self.assertIsNone(_extract_json("这不是JSON"))
        self.assertIsNone(_extract_json(""))
        self.assertIsNone(_extract_json(None))


class TestExceptionClass(unittest.TestCase):
    def test_server_api_exhausted_defined(self):
        """回归测试：原代码 ServerAPIExhausted 的 docstring 少了闭合引号，
        导致整个 ai_client.py 语法错误无法 import。这里确保类能正常实例化。"""
        e = ServerAPIExhausted("boom")
        self.assertIsInstance(e, Exception)
        self.assertEqual(str(e), "boom")


if __name__ == "__main__":
    unittest.main()
