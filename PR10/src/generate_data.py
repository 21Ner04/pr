# ВАРИАНТ D: Краткосрочная аренда Airbnb-стиля (capstone_D.db)
import os, sqlite3, numpy as np, pandas as pd

def generate_variant_D(db_path: str = 'data/raw/capstone_D.db', seed: int = 42):
    os.makedirs(os.path.dirname(db_path) or '.', exist_ok=True)
    rng = np.random.default_rng(seed + ord('D'))
    n_l, n_b = 1_200, 16_000
    hoods = ['Center', 'OldTown', 'Riverside', 'GreenPark', 'North']
    mults = {'Center': 1.45, 'OldTown': 1.30, 'Riverside': 1.12, 'GreenPark': 0.95, 'North': 0.78}
    h_arr = rng.choice(hoods, n_l, p=[0.24, 0.20, 0.20, 0.18, 0.18])
    rtype = rng.choice(['Entire apt', 'Private room'], n_l, p=[0.66, 0.34])
    has_ac = (rng.random(n_l) < np.where(np.isin(h_arr, ['Center', 'OldTown']), 0.45, 0.25)).astype('int8')
    base_p = np.round(np.where(rtype == 'Entire apt', 120, 62) * np.array([mults[h] for h in h_arr])
                      * np.where(has_ac == 1, 1.20, 1.0) * rng.lognormal(0, 0.18, n_l), 0)
    listings = pd.DataFrame({
        'listing_id': np.arange(1, n_l + 1), 'neighborhood': h_arr, 'room_type': rtype,
        'has_ac': has_ac, 'base_price_eur': base_p, 'superhost': (rng.random(n_l) < 0.28).astype('int8')
    })
    listings.loc[rng.choice(n_l, 40, replace=False), 'neighborhood'] = 'N/A'  # 40 заглушек 'N/A'
    lid = rng.integers(1, n_l + 1, n_b)
    b_dt = pd.Timestamp('2026-01-01') + pd.to_timedelta(rng.integers(0, 180*24*60, n_b), unit='m')
    nights = rng.choice([1, 2, 3, 4, 5, 7], n_b, p=[0.18, 0.30, 0.22, 0.14, 0.10, 0.06])
    paid = np.round(listings['base_price_eur'].to_numpy()[lid - 1] * nights * np.where(b_dt.month.isin([5, 6]), 1.25, 1.0), 0)
    paid[rng.choice(n_b, 65, replace=False)] = -50.0  # 65 отрицательных оплат
    canc = (rng.random(n_b) < np.where(nights >= 5, 0.24, 0.11)).astype('int8')
    bookings = pd.DataFrame({
        'booking_id': np.arange(1, n_b + 1), 'listing_id': lid,
        'checkin_dt': b_dt.strftime('%Y-%m-%d'),
        'checkout_dt': (b_dt + pd.to_timedelta(nights, unit='D')).strftime('%Y-%m-%d'),
        'nights': nights, 'total_eur': paid, 'is_cancelled': canc
    })
    bookings = pd.concat([bookings, bookings.sample(130, random_state=seed)], ignore_index=True)
    with sqlite3.connect(db_path) as conn:
        listings.to_sql('listings', conn, if_exists='replace', index=False)
        bookings.to_sql('bookings', conn, if_exists='replace', index=False)
    print(f"БД D готова: listings={len(listings)}, bookings={len(bookings)}")

if __name__ == '__main__':
    import sys
    db = sys.argv[1] if len(sys.argv) > 1 else 'data/raw/capstone_D.db'
    generate_variant_D(db)
