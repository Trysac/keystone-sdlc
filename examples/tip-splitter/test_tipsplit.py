import unittest

from tipsplit import main, split


class SplitTests(unittest.TestCase):
    def test_r1_shares_sum_to_total_plus_tip(self):
        self.assertEqual(split(10000, 15, 3), [3834, 3833, 3833])
        self.assertEqual(sum(split(9999, 18, 7)), 9999 + 1800)

    def test_r2_remainder_goes_to_first_people(self):
        self.assertEqual(split(100, 0, 3), [34, 33, 33])
        self.assertEqual(split(0, 20, 2), [0, 0])

    def test_r3_tip_rounds_half_up(self):
        # 10% of 1005 is 100.5 cents; banker's rounding would give 100.
        self.assertEqual(split(1005, 10, 1), [1106])

    def test_r4_rejects_invalid_input(self):
        for args in [(1000, 10, 0), (-1, 10, 2), (1000, -5, 2), (1000, 101, 2)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                split(*args)

    def test_cli_exit_codes(self):
        self.assertEqual(main(["10000", "15", "3"]), 0)
        self.assertEqual(main(["10000", "15"]), 2)
        self.assertEqual(main(["10000", "15", "0"]), 2)


if __name__ == "__main__":
    unittest.main()
