import base64
import unittest

class Counterexamples(unittest.TestCase):
    def test_projection(self):
        a,b=[1,2,3],[3,2,1]
        self.assertEqual(sum(a),sum(b))
        self.assertNotEqual(a,b)
    def test_part(self):
        self.assertTrue({1,2} < {1,2,3})
    def test_unknown(self):
        self.assertIsNot(None,False)
        self.assertNotEqual(None,[])
    def test_font(self):
        requested,declared,rendered="A","A","B"
        self.assertEqual(requested,declared)
        self.assertNotEqual(requested,rendered)
    def test_constraints(self):
        self.assertFalse(all([True,False]))
    def test_encoding(self):
        self.assertEqual(base64.b64decode("SGVsbG8=",validate=True),b"Hello")
    def test_patch(self):
        self.assertEqual({**{"a":1,"b":2},"a":3},{"a":3,"b":2})

if __name__ == "__main__":
    unittest.main()
