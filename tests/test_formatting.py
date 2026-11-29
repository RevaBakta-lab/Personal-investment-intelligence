import unittest

from utils.formatting import format_currency, format_percent


class FormattingTest(unittest.TestCase):
    def test_idr(self):
        self.assertEqual(format_currency(8000000, "IDR"), "Rp8.000.000")
        self.assertEqual(format_currency(-1500, "IDR"), "-Rp1.500")
        self.assertEqual(format_currency(-0.2, "IDR"), "Rp0")

    def test_usd_and_other(self):
        self.assertEqual(format_currency(1234.5, "USD"), "$1,234.50")
        self.assertEqual(format_currency(10, "EUR"), "EUR 10.00")

    def test_percent(self):
        self.assertEqual(format_percent(12.345), "12.35%")


if __name__ == "__main__":
    unittest.main()
