import unittest

from prepare_previous_migrations import verify_forward_only


class MigrationScopeTest(unittest.TestCase):
    def test_accepts_bootstrap_and_new_forward_migrations(self):
        prior = {"V1__bootstrap.sql": b"SELECT 1;\n"}
        verify_forward_only({}, prior)
        verify_forward_only(prior, {**prior, "V2__next.sql": b"SELECT 2;\n"})

    def test_rejects_rewritten_or_removed_integrated_migrations(self):
        prior = {"V1__bootstrap.sql": b"SELECT 1;\n"}
        for candidate in ({}, {"V1__bootstrap.sql": b"SELECT 2;\n"}):
            with self.subTest(candidate=candidate), self.assertRaisesRegex(ValueError, "Integrated"):
                verify_forward_only(prior, candidate)

    def test_rejects_reordered_and_equivalent_versions(self):
        prior = {"V2__current.sql": b"SELECT 2;\n"}
        for name in ("V1__late.sql", "V02.0__duplicate.sql"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                verify_forward_only(prior, {**prior, name: b"SELECT 1;\n"})


if __name__ == "__main__":
    unittest.main()
