import { useState } from "react";
import { toLocalInput } from "../format.js";

export default function TripForm({ loading, onSubmit }) {
  const [form, setForm] = useState(() => ({
    origin: "Denver, CO",
    destination: "Chicago, IL",
    departure: toLocalInput(new Date(Date.now() + 3600000)),
    load_lb: 35000,
    interval_miles: 25,
  }));

  const field = (name) => ({
    name,
    value: form[name],
    required: true,
    onChange: (event) => setForm({ ...form, [name]: event.target.value }),
  });

  function submit(event) {
    event.preventDefault();
    onSubmit({
      ...form,
      departure: new Date(form.departure).toISOString(),
      load_lb: Number(form.load_lb),
      interval_miles: Number(form.interval_miles),
    });
  }

  return (
    <form className="trip-form" onSubmit={submit}>
      <label className="wide">
        Origin
        <input {...field("origin")} placeholder="City, address or lat, lon" />
      </label>
      <label className="wide">
        Destination
        <input {...field("destination")} placeholder="City, address or lat, lon" />
      </label>
      <label className="wide">
        Departure (your local time)
        <input type="datetime-local" {...field("departure")} />
      </label>
      <label>
        Load weight (lb)
        <input type="number" min="0" max="80000" step="1" {...field("load_lb")} />
      </label>
      <label>
        Check weather every
        <select {...field("interval_miles")}>
          {[10, 25, 50].map((miles) => (
            <option key={miles} value={miles}>
              {miles} miles
            </option>
          ))}
        </select>
      </label>
      <button className="wide" disabled={loading}>
        {loading ? "Checking routes and weather..." : "Plan trip"}
      </button>
    </form>
  );
}
