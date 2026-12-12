"""Checks the worker. Merely importing this file changes ``services.process``."""

import unittest

import consumers.worker


class WorkerCheck(unittest.TestCase):
    def test_lifecycle_trail(self):
        self.assertEqual(
            consumers.worker.run("order-42"),
            ["order-42:received", "order-42:validated", "order-42:processed"],
        )


if __name__ == "__main__":
    unittest.main()
