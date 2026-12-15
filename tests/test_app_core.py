from pathlib import Path
import sys
import tempfile
import unittest
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))

from accounts import init_db, register, login
from src.config import DEFAULT_RAW_FILE,CLEAN_FILE
from src.comparables import select_comparables, price_reference
from src.modeling import load_training_artifacts,predict_car


class AppCoreTests(unittest.TestCase):
    def test_register_login(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'accounts.db'
            init_db(path)
            ok, _=register('student_01','student@example.com','password123',path)
            self.assertTrue(ok)
            self.assertTrue(login('student_01','password123',path))
            self.assertFalse(login('student_01','wrongpassword',path))

    def test_diesel_data_present(self):
        df=pd.read_csv(DEFAULT_RAW_FILE)
        diesel=df.loc[df['fuel']=='Dầu']
        self.assertGreaterEqual(len(diesel),500)
        self.assertEqual(set(diesel['brand']), {'Ford','Hyundai','Toyota'})

    def test_diesel_comparables(self):
        df=pd.read_csv(CLEAN_FILE)
        car=dict(brand='Ford',model='Everest',version='Premium',year=2023,
                 mileage_km=40000,transmission='Tự động',fuel='Dầu',location='TP.HCM')
        comps, rule=select_comparables(df,car)
        self.assertGreaterEqual(len(comps),3)
        self.assertEqual(set(comps['fuel']),{'Dầu'})
        self.assertGreater(price_reference(comps)['median'],0)

    def test_prediction(self):
        model,meta=load_training_artifacts()
        car=dict(brand='Ford',model='Everest',version='Premium',year=2023,
                 mileage_km=40000,transmission='Tự động',fuel='Dầu',location='TP.HCM')
        self.assertGreater(predict_car(model,car),0)
        self.assertEqual(meta['schema_version'],'fuel_diesel_v2')

if __name__=='__main__':
    unittest.main()
