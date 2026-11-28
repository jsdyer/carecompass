import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from refresh import bc, bc_vacancy_date


class BCMappingTests(unittest.TestCase):
    def listing(self, **overrides):
        return bc({'FACILITY_ID': '4875', 'OCCUPANT_NAME': '1941 Early Learners Montessori', **overrides})

    def test_explicit_age_groups_and_distinct_licensed_preschool(self):
        row = self.listing(SRVC_UNDER36_IND='Y', SRVC_30MOS_5YRS_IND='Y', SRVC_LICPRE_IND='N')
        self.assertIs(row['ages']['under36'], True)
        self.assertIs(row['ages']['preschool'], True)
        self.assertIs(row['programs']['preschool'], False)
        preschool = self.listing(SRVC_LICPRE_IND='Y', SRVC_30MOS_5YRS_IND='N')
        self.assertIs(preschool['ages']['preschool'], True)
        self.assertIs(preschool['programs']['preschool'], True)
        self.assertIsNone(preschool['programs']['full_day'])
        self.assertIsNone(preschool['ages']['school'])

    def test_missing_and_default_age_or_program_flags_remain_unknown(self):
        for default, description in [('Unknown', 'Unknown'), ('N', 'None')]:
            with self.subTest(default=default):
                row = self.listing(SRVC_UNDER36_IND=default, SRVC_30MOS_5YRS_IND=default,
                                   SRVC_LICPRE_IND=default, SRVC_OOS_KINDER_IND=default,
                                   SRVC_OOS_GR1_AGE12_IND=default, DESC_PROGRAMS_PROVIDED=description,
                                   SERVICE_TYPE_DESC='Licensed Group')
                self.assertTrue(all(v is None for v in row['ages'].values()))
                self.assertTrue(all(v is None for v in row['programs'].values()))
        kindergarten = self.listing(SRVC_OOS_KINDER_IND='Y', SRVC_OOS_GR1_AGE12_IND='N')
        self.assertIs(kindergarten['programs']['school_kindergarten'], True)
        self.assertIs(kindergarten['programs']['school_grades'], False)
        self.assertIs(kindergarten['ages']['school'], True)

    def test_vacancy_uses_explicit_status_and_real_calendar_date(self):
        for unknown in ['Unknown', None]:
            row = self.listing(VACANCY_IND=unknown, VACANCY_FOR_LICENSE='N_Licensed Group',
                               VACANCY_LAST_UPDATE_DATE='20260807215033+00:00')
            self.assertIsNone(row['vacancy'])
            self.assertIsNone(row['vacancy_updated'])
        for raw, expected in [('Y',True), ('N',False)]:
            row = self.listing(VACANCY_IND=raw, VACANCY_LAST_UPDATE_DATE='20260807215033+00:00',
                               VACANCY_SRVC_LICPRE_IND=raw)
            self.assertIs(row['vacancy'], expected)
            self.assertIs(row['vacancy_by_age']['licensed_preschool'], expected)
            self.assertEqual(row['vacancy_updated'], '2026-08-07')
        for bad in ['Unknown', '', None, '20260230', '20260230201113+00:00', '2026-14-01', '20260101009900+00:00']:
            self.assertIsNone(bc_vacancy_date(bad))

    def test_attested_name_is_bound_to_exact_source_identity(self):
        raw = "?AQ'AMNIK DAYCARE"
        fields = {'FACILITY_ID':'1036', 'OCCUPANT_NAME':raw, 'LOCALITY':'CRANBROOK'}
        attested = self.listing(**fields)
        self.assertEqual(attested['name'], 'ʔaq̓amnik̓ Daycare')
        self.assertEqual(attested['source_name'], raw)
        self.assertIn('aqam.net', attested['name_source_url'])
        for key, value in [('FACILITY_ID','other'), ('LOCALITY','Elsewhere'), ('OCCUPANT_NAME','Published new name')]:
            changed = self.listing(**{**fields, key:value})
            self.assertNotIn('name_source_url',changed)
        alternate = "Tletinqox ?Esqax Raven's Nest Child Care Center"
        self.assertEqual(self.listing(FACILITY_ID='5776',OCCUPANT_NAME=alternate)['name'], alternate)
