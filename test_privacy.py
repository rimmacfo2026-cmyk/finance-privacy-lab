import unittest
from privacy import PrivacyEngine
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.engine=PrivacyEngine()
    def test_example(self):
        text="ФИО: Иванов Иван Иванович\nИНН: 000000000000\nСНИЛС: 000-000-000 00\nПаспорт: 00 00 000000\nТелефон: +7 (000) 000-00-00\nEmail: employee@example.com\nДата рождения: 01.01.1990\nАдрес регистрации: г. Учебный, ул. Примерная, д. 0\nРасчётный счёт: 00000000000000000000\nБИК: 000000000\nТабельный номер: TEST-001\nСумма расходов: 35 000 ₽"
        r=self.engine.process(text)
        self.assertEqual(r["total"],11)
        for forbidden in ["Иванов Иван Иванович","000000000000","000-000-000 00","00 00 000000","+7 (000) 000-00-00","employee@example.com","01.01.1990","г. Учебный","000000000","TEST-001"]:
            self.assertNotIn(forbidden,r["text"])
        self.assertIn("35 000 ₽",r["text"])
        self.assertIn("ИНН:",r["text"])
    def test_ops(self):
        v="Email: employee@example.com"
        self.assertEqual(self.engine.process(v,"remove")["text"],"Email: ")
        self.assertEqual(self.engine.process(v,"mask")["text"],"Email: "+"*"*20)
        r=self.engine.process(v+"\n"+v,"token")
        self.assertEqual(r["text"].count("[EMAIL_ADDRESS_001]"),2)
    def test_not_all_numbers(self):
        self.assertEqual(self.engine.process("Сумма расходов: 35000 ₽")["total"],0)
    def test_unlabeled_inn_not_claimed(self):
        self.assertEqual(self.engine.process("000000000000")["total"],0)
    def test_invalid_ip(self):
        self.assertEqual(self.engine.process("999.999.999.999")["total"],0)
    def test_additional_fields(self):
        r=self.engine.process("Банковская карта: 0000 0000 0000 0000\nКПП: 000000000\nОГРН: 0000000000000")
        self.assertEqual(r["total"],3)
if __name__=="__main__": unittest.main()
