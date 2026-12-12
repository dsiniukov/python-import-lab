"""Checks the public API through the package attribute at call time."""

import unittest

import services


class PublicApiCheck(unittest.TestCase):
    def test_process_through_package_attribute(self):
        self.assertEqual(services.process("order-42"), "processed:order-42")


if __name__ == "__main__":
    unittest.main()
