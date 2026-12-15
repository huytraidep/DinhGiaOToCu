from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
MODELS_DIR = BASE_DIR / "models"

MODEL_FILE = MODELS_DIR / "car_price_pipeline.joblib"
METADATA_FILE = MODELS_DIR / "training_metadata.json"
DEFAULT_RAW_FILE = RAW_DIR / "cars_demo.csv"
CLEAN_FILE = PROCESSED_DIR / "cars_clean.csv"
FLAGGED_FILE = PROCESSED_DIR / "cars_suspicious.csv"
UPDATES_DIR = BASE_DIR / "data" / "updates"
UPDATE_CONFIG_FILE = BASE_DIR / "config" / "data_updates.json"

NUMERIC_FEATURES = ["year", "mileage_km"]
CATEGORICAL_FEATURES = ["brand", "model", "version", "transmission", "fuel", "location"]
FEATURES = CATEGORICAL_FEATURES + NUMERIC_FEATURES

REQUIRED_COLUMNS = [
    "brand", "model", "year", "mileage_km", "transmission", "fuel", "location", "price_million"
]
OPTIONAL_DEFAULTS = {
    "version": "Standard",
    "source": "Không rõ nguồn",
    "listing_url": "",
    "collected_at": "",
}
