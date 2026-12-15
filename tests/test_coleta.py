import unittest
from coleta import seletor


class Coleta(unittest.TestCase):
    def test_filtros(self):
        produto = dict(itemId=1, productName="Panela com tampa", priceMin=42,
                       priceMax=42, priceDiscountRate=10, commissionRate=0.1,
                       ratingStar=5, sales=200, imageUrl="https://example.org/foto",
                       offerLink="https://s.shopee.com.br/exemplo")
        self.assertEqual(seletor.META, 80)
        self.assertEqual(seletor.filtrar(produto)["id"], "1")
        for campo, valor in [('priceMax', 50), ('imageUrl', ''), ('ratingStar', 3),
                             ('priceDiscountRate', 9), ('sales', 90)]:
            with self.subTest(campo=campo):
                self.assertIsNone(seletor.filtrar({**produto, campo: valor}))
