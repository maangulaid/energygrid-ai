# ---
# jupyter:
#   jupytext:
#     formats: ipynb,py:percent
# ---

# %% [markdown]
# # 01 · Source exploration and M1 verification
# Answer every `[VERIFY-M1]` item from docs/MASTER_PLAN.md and record results in
# docs/data_card.md and the ADRs.
#
# Checklist:
# 1. EIA respondent / region codes for ERCOT (`ERCO` vs `TEX`).
# 2. Units and the hour-ending convention of the `period` field.
# 3. Maximum page size; first available date; `DF` availability.
# 4. Open-Meteo historical forecast coverage and lead times.

# %%
from datetime import UTC, datetime, timedelta

from energygrid.config import get_settings
from energygrid.sources.eia import EIAClient, region_rows_to_frame

settings = get_settings()
assert settings.eia_api_key, "Set EIA_API_KEY in .env"
client = EIAClient(settings.eia_api_key.get_secret_value())

# %%
end = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
start = end - timedelta(days=3)
rows = [r for page in client.region_data("ERCO", start, end) for r in page.rows]
df = region_rows_to_frame(rows)
df.pivot_table(index="timestamp_utc", columns="type", values="value").tail(24)

# %%
df["value_units"].value_counts()
