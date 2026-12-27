"""Cut a small airline out of the tau-bench database (MIT licence) for the demo."""

import json

from bench.tau import DATA

CUSTOMERS = {
    "aarav_ahmed_6699": "wants to cancel two trips",
    "raj_sanchez_7340": "was told by phone that a cancellation is approved",
    "mei_brown_7075": "asks for compensation",
    "noah_muller_9847": "asks for compensation",
    "olivia_gonzalez_2305": "wants a later flight",
    "sophia_silva_7557": "wants to book",
}


def main() -> None:
    source = DATA / "tau_2025_06/data/tau2/domains/airline/db.json"
    db = json.loads(source.read_text())
    users = {u: db["users"][u] for u in CUSTOMERS}
    trips = {r: db["reservations"][r] for u in users.values() for r in u["reservations"]}
    needed = {(f["flight_number"], f["date"]) for t in trips.values() for f in t["flights"]}
    routes = {(f["origin"], f["destination"]) for t in trips.values() for f in t["flights"]}
    days = {date for _, date in needed}
    flights = {}
    for number, flight in db["flights"].items():
        on_route = (flight["origin"], flight["destination"]) in routes
        dates = {
            d: v
            for d, v in flight["dates"].items()
            if (number, d) in needed or (on_route and d in days)
        }
        if dates:
            flights[number] = {**flight, "dates": dates}
    out = {"users": users, "reservations": trips, "flights": flights}
    path = DATA.parent / "src/airline_demo/airline.json"
    path.write_text(json.dumps(out, separators=(",", ":")))
    print(len(users), len(trips), len(flights), path.stat().st_size)


if __name__ == "__main__":
    main()
