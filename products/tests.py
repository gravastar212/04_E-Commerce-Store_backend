import pytest
from django.urls import reverse
from rest_framework.test import APIClient
from products.models import Category, Product

@pytest.mark.django_db
def test_list_products():
    cat = Category.objects.create(name="Electronics", slug="electronics")
    Product.objects.create(name="Laptop", category=cat, price=999.99)
    client = APIClient()
    url = reverse('product-list')
    resp = client.get(url)
    assert resp.status_code == 200
    assert resp.json()[0]['name'] == "Laptop"