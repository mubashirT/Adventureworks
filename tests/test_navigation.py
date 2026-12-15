from pathlib import Path
import unittest
import streamlit as st
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from reading import READINGS, reading_sections

APP = Path(__file__).resolve().parents[1] / 'app.py'


class NavigationTests(unittest.TestCase):
    def setUp(self):
        editor = patch('sql_editor.render_sql_editor', side_effect=lambda value, **kw:
                       st.text_area('SQL query', key=kw['key']))
        editor.start()
        self.addCleanup(editor.stop)

    def test_week_one_sections_and_return_to_questions(self):
        with patch('query_runner.psycopg.connect') as connect:
            page = AppTest.from_file(str(APP), default_timeout=10).run()
            self.assertEqual(len(page.tabs), 4)
            self.assertFalse(page.radio)
            page.text_area(key='sql_basic-1a').set_value('SELECT 17 AS draft;').run()
            page.button(key='previous_section').click().run()
            page.button(key='previous_section').click().run()
            page.button(key='previous_section').click().run()
            page.button(key='previous_section').click().run()
            content = '\n'.join(item.value for item in page.markdown)
            self.assertIn('What is data engineering?', content)
            self.assertNotIn('A simple data lifecycle', content)
            self.assertNotIn('Meet the business: AdventureWorks', content)
            self.assertFalse(any(button.key == 'previous_section' for button in page.button))
            page.button(key='next_section').click().run()
            content = '\n'.join(item.value for item in page.markdown)
            self.assertIn('Collect → Store → Clean/transform → Make available', content)
            self.assertFalse(page.text_area)
            page.button(key='next_section').click().run()
            self.assertTrue(any('Reading and video resources' in item.value for item in page.markdown))
            page.button(key='next_section').click().run()
            self.assertIn('Week 1: Foundations', [item.value for item in page.header])
            content = '\n'.join(item.value for item in page.markdown)
            self.assertIn('## AdventureWorks business and schema', content)
            self.assertIn('What problem does the database solve?', content)
            self.assertEqual(len(page.get('image')), 1)
            self.assertEqual(page.get('download_button')[0].proto.label, 'Download complete schema (SVG)')
            self.assertEqual(page.button(key='next_section').label, 'Next: SQL practice →')
            page.button(key='next_section').click().run()
            self.assertEqual(len(page.tabs), 4)
            self.assertEqual(page.text_area(key='sql_basic-1a').value, 'SELECT 17 AS draft;')
            self.assertFalse(page.exception)
            connect.assert_not_called()

    def test_next_crosses_weeks_and_ends_at_final_section(self):
        with patch('query_runner.psycopg.connect') as connect:
            page = AppTest.from_file(str(APP), default_timeout=10).run()
            topics = (
                'Dimensional modeling basics', 'Surrogate keys', 'Full Load',
                'Change Data Capture (CDC)', 'Slowly Changing Dimensions Type 2 (SCD 2)',
                'SCD Type 1 versus Type 2', 'Simple data quality checks',
                'Data Engineering Problem Statement',
                'Designed star schema',
            )
            for topic in topics:
                self.assertEqual(page.button(key='next_section').label, f'Next: {topic} →')
                page.button(key='next_section').click().run()
                self.assertIn('Week 2: Dimensional Modeling', [item.value for item in page.header])
                self.assertTrue(any(f'## {topic}' in item.value for item in page.markdown))
                self.assertFalse(page.exception)
                self.assertFalse(page.text_area)
            self.assertEqual(page.button(key='next_section').label, 'Next: Data management →')
            page.button(key='previous_section').click().run()
            self.assertTrue(any('## Data Engineering Problem Statement' in item.value for item in page.markdown))
            connect.assert_not_called()

    def test_data_management_is_the_final_page(self):
        page = AppTest.from_file(str(APP), default_timeout=10).run()
        while any(button.key == 'next_section' for button in page.button):
            page.button(key='next_section').click().run()
        self.assertIn('Data management', [item.value for item in page.header])
        self.assertTrue(any('end of the course' in item.value for item in page.caption))
        self.assertFalse(page.exception)

    def test_data_management_belongs_to_week_two(self):
        with patch('streamlit.navigation',wraps=st.navigation) as navigation:
            page=AppTest.from_file(str(APP),default_timeout=10).run()
        groups=navigation.call_args.args[0]
        self.assertNotIn('Data tools',groups)
        self.assertIn('Data management',[item.title for item in groups['Week 2: Dimensional Modeling']])
        self.assertNotIn('Data management',[item.title for item in groups['Week 1: Foundations']])
        self.assertFalse(page.exception)

    def test_week_two_business_scenario_is_a_separate_section(self):
        sections = dict(reading_sections('Week 2: Dimensional Modeling'))
        content = sections['Data Engineering Problem Statement']
        for text in ('Historical Regional Sales & Customer Migration Analysis', 'California', 'Texas',
                     'Accurate Historical Attribution', 'Margin & Discount Impact', 'standard costs'):
            self.assertIn(text, content)

    def test_all_reading_content_is_preserved(self):
        for week, content in READINGS.items():
            sections = reading_sections(week)
            self.assertTrue(all(title and body.startswith(f'## {title}\n') for title, body in sections))
            self.assertEqual('\n'.join(body for _, body in sections), content.strip())


if __name__ == '__main__':
    unittest.main()
