import pandas as pd

class FipsCityLookup:
    """
    Utility for converting between FIPS codes and city/town names
    using the provided cleaned.csv file.

    Expected columns:
      - FIPS           : county/place FIPS code
      - Name_cleaned   : cleaned city/town name
      - State Name     : full state name
    """

    def __init__(self, csv_path: str):
        # Read CSV, keep FIPS as string so we preserve leading zeros if any.
        self.df = pd.read_csv(csv_path, dtype={"FIPS": "string"})
        self.df["FIPS"] = self.df["FIPS"].str.strip()

        # Normalized versions for case-insensitive lookups
        self.df["Name_cleaned_norm"] = (
            self.df["Name_cleaned"].astype(str).str.strip().str.casefold()
        )
        self.df["State Name_norm"] = (
            self.df["State Name"].astype(str).str.strip().str.casefold()
        )

    # ---------- Core helpers (non-interactive) ----------

    def _fip_to_cities(self, fips: str):
        """Return all (city, state, fips) rows that match a given FIPS."""
        fips = str(fips).strip()
        subset = self.df[self.df["FIPS"] == fips]

        return [
            {
                "city": row["Name_cleaned"],
                "state": row["State Name"],
                "fips": row["FIPS"],
            }
            for _, row in subset.iterrows()
        ]

    def CitytoFIPOptions(self, city: str):
        """
        Return all (city, state, fips) rows whose Name_cleaned matches `city`
        (case-insensitive). Does NOT prompt the user; just returns all matches.
        """
        norm = city.strip().casefold()
        subset = self.df[self.df["Name_cleaned_norm"] == norm]

        return [
            {
                "city": row["Name_cleaned"],
                "state": row["State Name"],
                "fips": row["FIPS"],
            }
            for _, row in subset.iterrows()
        ]

    # ---------- Public API (with the names you requested) ----------

    def FIPtoCities(self, fips: str):
        """
        Input: FIPS (string or int)
        Output: list of dicts: { "city": ..., "state": ..., "fips": ... }
        """
        return self._fip_to_cities(fips)

    def CitytoFIP(self, city: str):
        """
        Input: city name (string).

        Behavior:
          - If no matches: prints a message and returns None.
          - If exactly one match: returns its FIPS (string).
          - If multiple matches (same city name in multiple states/FIPS):
                - prints all options with index, state, and FIPS
                - asks user to choose one by number
                - returns the chosen FIPS
        """
        options = self.CitytoFIPOptions(city)

        if not options:
            print(f"No matches found for city '{city}'.")
            return None

        if len(options) == 1:
            opt = options[0]
            print(
                f"Found unique match: {opt['city']}, {opt['state']} "
                f"(FIPS {opt['fips']})"
            )
            return opt["fips"]

        # Multiple options → ask user to choose
        print(f"Multiple matches found for '{city}':")
        for i, opt in enumerate(options, start=1):
            print(f"{i}. {opt['city']}, {opt['state']} (FIPS {opt['fips']})")

        while True:
            choice = input(f"Select an option (1-{len(options)}): ").strip()
            try:
                idx = int(choice)
                if 1 <= idx <= len(options):
                    selected = options[idx - 1]
                    print(
                        f"Selected: {selected['city']}, {selected['state']} "
                        f"(FIPS {selected['fips']})"
                    )
                    return selected["fips"]
                else:
                    print("Choice out of range. Try again.")
            except ValueError:
                print("Please enter a valid number.")

    def CitytoCities(self, city: str):
        """
        Input: city name (string).
        Output: list of dicts: { "city": ..., "state": ..., "fips": ... }

        Logic:
          City → (maybe multiple FIPS; user chooses one) → all cities in that FIPS.
        """
        fips = self.CitytoFIP(city)
        if fips is None:
            return []
        return self.FIPtoCities(fips)
if __name__ == "__main__":
    lookup = FipsCityLookup("cleaned.csv")

    # 1. FIP → all cities in that FIP
    cities = lookup.FIPtoCities("116312")
    print(cities)

    # 2. City → FIP (with interactive disambiguation if needed)
    fips = lookup.CitytoFIP("Scott")
    print("Chosen FIPS:", fips)

    # 3. City → all cities in the same FIP
    all_cities_same_fip = lookup.CitytoCities("Scott")
    print(all_cities_same_fip)