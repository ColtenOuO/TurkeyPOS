"""
匯入阿不拉海鮮菜單。

用法：
    python scripts/seed_db.py            # 只新增缺少的分類 / 品項
    python scripts/seed_db.py --replace  # 另外把不在此菜單中的舊分類與品項移到回收桶（軟刪除）

價格為 0 的品項代表「時價」，前台會顯示「時價」。
"""
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.session import SessionLocal
from app.models.product import Category, Product

MARKET_PRICE = 0.0  # 時價

# (分類, [(品名, 價格), ...])，依菜單順序排列
MENU = [
    ("涼拌・川燙", [
        ("川燙白蝦", 300),
        ("川燙小卷", 250),
        ("魚蛋沙拉", 320),
        ("涼拌蘆筍", 280),
        ("涼拌海菜", 250),
        ("生魚片", 350),
    ]),
    ("海鮮熱炒", [
        ("豆豉鮮蚵", 300),
        ("炒蛤蜊", 250),
        ("絲瓜蛤蜊", 250),
        ("炒透抽", 380),
        ("泰式醬軟絲", 350),
        ("炒鯊魚", 280),
        ("曼波魚炒鯊魚", 400),
        ("炒魚肚", 280),
        ("炒海菜", 250),
    ]),
    ("肉類・時蔬", [
        ("薑絲大腸", 280),
        ("炒五花肉", 250),
        ("咖哩沙茶炒牛肉", 300),
        ("炒水蓮", 180),
        ("炒筍", 250),
        ("紅燒豆腐", 250),
    ]),
    ("酥炸", [
        ("蚵酥", 300),
        ("炸鰻魚", 280),
    ]),
    ("蒸煮・大菜", [
        ("清蒸鮑魚（10顆）", 700),
        ("紅燒海參", 500),
        ("清蒸虎斑", 780),
        ("文昌雞（半隻）", 680),
    ]),
    ("湯品", [
        ("蛤蜊湯", 250),
        ("紅魽魚湯", MARKET_PRICE),
    ]),
    ("時價活海鮮", [
        ("活龍蝦", MARKET_PRICE),
        ("清蒸沙公（季節性）", MARKET_PRICE),
        ("青雞魚", MARKET_PRICE),
        ("倒吊魚", MARKET_PRICE),
        ("龍占魚", MARKET_PRICE),
    ]),
]


def seed(replace: bool = False):
    db = SessionLocal()
    try:
        keep_categories = set()
        keep_products = set()

        for cat_order, (cat_name, items) in enumerate(MENU, start=1):
            cat = db.query(Category).filter_by(name=cat_name).first()
            if not cat:
                cat = Category(name=cat_name)
                db.add(cat)
            cat.sort_order = cat_order
            cat.is_deleted = False
            db.flush()
            keep_categories.add(cat.id)

            for prod_order, (name, price) in enumerate(items, start=1):
                prod = db.query(Product).filter_by(name=name).first()
                if not prod:
                    prod = Product(name=name)
                    db.add(prod)
                prod.category_id = cat.id
                prod.base_price = float(price)
                prod.sort_order = prod_order
                prod.is_deleted = False
                db.flush()
                keep_products.add(prod.id)

        removed = 0
        if replace:
            # 軟刪除：舊訂單仍參照這些品項，不能真的刪掉；可從管理後台回收桶復原
            for prod in db.query(Product).filter(Product.is_deleted == False).all():
                if prod.id not in keep_products:
                    prod.is_deleted = True
                    removed += 1
            for cat in db.query(Category).filter(Category.is_deleted == False).all():
                if cat.id not in keep_categories:
                    cat.is_deleted = True
                    removed += 1

        db.commit()
        total = sum(len(items) for _, items in MENU)
        print(f"Seeded seafood menu: {len(MENU)} categories, {total} items. Moved {removed} old entries to trash.")
    except Exception as e:
        print(f"Error seeding data: {e}")
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed(replace="--replace" in sys.argv)
