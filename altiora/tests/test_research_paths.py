"""Article identity must not depend on unrelated directory sort order."""
import unittest
from altiora.research import ARTICLES, verify_article1, verify_manifests


class ResearchPathsTests(unittest.TestCase):
    def test_numbered_articles_have_explicit_identity(self):
        self.assertEqual(ARTICLES[1].parent.name, '01-finding-high-mountains')
        self.assertEqual(ARTICLES[2].parent.name, '02-invisible-valley-to-mountain-wall')
        self.assertEqual(ARTICLES[3].parent.name, '03-looking-up-from-human-settlements')
        self.assertEqual(ARTICLES[4].parent.name, '04-scale-and-lens')
        self.assertEqual(verify_manifests(), 10)
        self.assertEqual(verify_article1()['retained_assessments'], 14)


if __name__ == '__main__': unittest.main()
