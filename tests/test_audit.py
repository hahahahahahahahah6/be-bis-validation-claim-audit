import datetime
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from be_bis_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Belgian BIS number', 'Belgium BIS number', 'BIS-nummer', 'Numero BIS'):
            self.assertEqual(claims('We validate ' + subject + '.'), (True, False))
            self.assertEqual(claims(subject + ' verification works.'), (True, False))
            self.assertEqual(claims('We do not check ' + subject + '.'), (False, True))
        self.assertEqual(claims('No checking Numero BIS; verify Belgian BIS number.'), (True, True))
        self.assertEqual(claims(prose('```python\nvalidate Belgian BIS number\n```\n~~~\ncheck Numero BIS\n~~~')), (False, False))
        self.assertEqual(claims('We validate BIS.'), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.be.bis\nstdnum.be.bis.validate(x)',
                       'import stdnum.be.bis as p\np.is_valid(x)',
                       'from stdnum.be import bis as p\np.is_valid(x)',
                       'from stdnum.be.bis import validate as check\ncheck(x)',
                       'from custom import is_valid_bis\nis_valid_bis(x)',
                       'obj.check_bis(x)', 'verify_bis(x)', 'validate_be_bis(x)',
                       'validate_belgian_bis(x)', 'validate_belgium_bis(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.be.bis import validate\nvalidate = other\nvalidate(x)',
                       'from stdnum.be import bis\nbis: object = other\nbis.validate(x)',
                       'from stdnum.be.bis import validate as validate_bis\nvalidate_bis = other\nvalidate_bis(x)',
                       'def validate(x): pass\nvalidate(x)',
                       'import stdnum.be.nn\nstdnum.be.nn.validate(x)',
                       'from stdnum.be.nn import validate as validate_bis\nvalidate_bis(x)',
                       'import stdnum.be.nn as p\np.check_bis(x)',
                       'from stdnum.be import nn as validate_bis\nvalidate_bis(x)',
                       'from stdnum.be import bis as p\np = other\np.check_bis(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Belgian BIS number.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.be.bis import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'be_bis_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-be-bis-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Numero BIS.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.be.bis import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-be-bis-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run([sys.executable, '-m', 'be_bis_validation_claim_audit', 'audit', str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))

    def test_version(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
        result = subprocess.run([sys.executable, '-m', 'be_bis_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_bis(self):
        from stdnum.be import bis
        from stdnum.exceptions import InvalidFormat, InvalidLength, InvalidChecksum, InvalidComponent
        for name in ('validate', 'is_valid', 'compact', 'format', 'get_birth_date', 'get_birth_year', 'get_birth_month', 'get_gender'):
            self.assertTrue(callable(getattr(bis, name)))
        for name in ('clean', 'calc_check_digit', 'info', 'split', 'mask', 'checksum', 'get_type'):
            self.assertFalse(hasattr(bis, name))
        for value, expected in (('98472899765', '98472899765'), ('98.47.28-997.65', '98472899765'), ('98 47 28 997 65', '98472899765'), ('98-47-28-997-65', '98472899765'), ('01490700185', '01490700185'), ('01 49 07 001 85', '01490700185'), ('98272899722', '98272899722'), (' 98472899765 ', '98472899765'), ('９８４７２８９９７６５', '98472899765')):
            self.assertEqual(bis.validate(value), expected)
            self.assertTrue(bis.is_valid(value))
        for value, expected in (('98472899765', '98.47.28-997.65'), ('123', '12.3.-.'), ('abcdefghijk', 'ab.cd.ef-ghi.jk'), ('', '..-.')):
            self.assertEqual(bis.format(value), expected)
        self.assertEqual(bis.get_birth_date('98.47.28-997.65'), datetime.date(1998, 7, 28))
        self.assertEqual(bis.get_birth_year('98.47.28-997.65'), 1998)
        self.assertEqual(bis.get_birth_month('98.47.28-997.65'), 7)
        self.assertEqual(bis.get_birth_date('01 49 07 001 85'), datetime.date(2001, 9, 7))
        self.assertEqual(bis.get_gender('98472899765'), 'M')
        self.assertEqual(bis.get_gender('01490700185'), 'M')
        self.assertIsNone(bis.get_gender('98272899722'))
        for getter in (bis.get_birth_date, bis.get_birth_year, bis.get_birth_month):
            with self.assertRaises(InvalidChecksum):
                getter('12345678901')
        for exc, values in ((InvalidFormat, ('', 'abc', '9847289976A', '98/47/28/997/65', '00000000000')), (InvalidLength, ('9847289976', '984728997650')), (InvalidChecksum, ('12345678901', '98472899764'))):
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(exc):
                        bis.validate(value)
                    self.assertFalse(bis.is_valid(value))
        for value in ('98072899776', '98332899764', '98532899710'):
            with self.subTest(value=value):
                with self.assertRaises(InvalidComponent):
                    bis.validate(value)


if __name__ == '__main__':
    unittest.main()
