import { useState, type SyntheticEvent } from "react";
import { apiRequest } from "../services/api";
import { useAuth } from "../context/AuthContext";

type VitalRecord = {
  id: string;
  patient_id: string;
  encounter_id: string;
  recorded_by: string;
  systolic_bp: number;
  diastolic_bp: number;
  heart_rate: number;
  temperature: number;
  respiratory_rate: number;
  oxygen_saturation: number;
  height_cm: number | null;
  weight_kg: number | null;
  bmi: number | null;
  blood_glucose: number | null;
  notes: string | null;
  recorded_at: string;
};

const initialForm = {
  patient_id: "",
  encounter_id: "",
  systolic_bp: "",
  diastolic_bp: "",
  heart_rate: "",
  temperature: "",
  respiratory_rate: "",
  oxygen_saturation: "",
  height_cm: "",
  weight_kg: "",
  blood_glucose: "",
  notes: "",
};

export default function Vitals() {
  const { accessToken, refreshAccessToken } = useAuth();

  const [form, setForm] = useState(initialForm);
  const [records, setRecords] = useState<VitalRecord[]>([]);
  const [historyEncounterId, setHistoryEncounterId] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const request = async (endpoint: string, options: RequestInit = {}) => {
    const response = await apiRequest(endpoint, {
      ...options,
      accessToken,
      refreshAccessToken,
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      throw new Error(
        typeof data.detail === "string" ? data.detail : "Something went wrong.",
      );
    }

    return data;
  };

  const updateField = (field: keyof typeof initialForm, value: string) => {
    setForm((previous) => ({ ...previous, [field]: value }));
  };

  const loadHistory = async (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    setMessage("");
    setLoading(true);

    try {
      const data = await request(
        `/vitals/encounter/${historyEncounterId.trim()}`,
      );
      setRecords(Array.isArray(data.items) ? data.items : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load vitals.");
      setRecords([]);
    } finally {
      setLoading(false);
    }
  };

  const submitVitals = async (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    setMessage("");

    if (Number(form.diastolic_bp) >= Number(form.systolic_bp)) {
      setError(
        "Diastolic blood pressure must be lower than systolic blood pressure.",
      );
      return;
    }

    setSaving(true);

    const payload = {
      patient_id: form.patient_id.trim(),
      encounter_id: form.encounter_id.trim(),
      systolic_bp: Number(form.systolic_bp),
      diastolic_bp: Number(form.diastolic_bp),
      heart_rate: Number(form.heart_rate),
      temperature: Number(form.temperature),
      respiratory_rate: Number(form.respiratory_rate),
      oxygen_saturation: Number(form.oxygen_saturation),
      height_cm: form.height_cm === "" ? null : Number(form.height_cm),
      weight_kg: form.weight_kg === "" ? null : Number(form.weight_kg),
      blood_glucose:
        form.blood_glucose === "" ? null : Number(form.blood_glucose),
      notes: form.notes.trim() || null,
    };

    try {
      await request("/vitals/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      setMessage("Vitals recorded successfully.");
      setForm(initialForm);

      if (historyEncounterId.trim() === payload.encounter_id) {
        const data = await request(`/vitals/encounter/${payload.encounter_id}`);
        setRecords(Array.isArray(data.items) ? data.items : []);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to record vitals.");
    } finally {
      setSaving(false);
    }
  };

  const fields: {
    key: keyof typeof initialForm;
    label: string;
    type?: string;
    required?: boolean;
    min?: number;
    max?: number;
    step?: string;
  }[] = [
    {
      key: "systolic_bp",
      label: "Systolic BP (mmHg)",
      required: true,
      min: 50,
      max: 300,
    },
    {
      key: "diastolic_bp",
      label: "Diastolic BP (mmHg)",
      required: true,
      min: 30,
      max: 200,
    },
    {
      key: "heart_rate",
      label: "Heart Rate (bpm)",
      required: true,
      min: 20,
      max: 300,
    },
    {
      key: "temperature",
      label: "Temperature (°C)",
      required: true,
      min: 25,
      max: 45,
      step: "0.1",
    },
    {
      key: "respiratory_rate",
      label: "Respiratory Rate",
      required: true,
      min: 1,
      max: 100,
    },
    {
      key: "oxygen_saturation",
      label: "Oxygen Saturation (%)",
      required: true,
      min: 0,
      max: 100,
      step: "0.1",
    },
    { key: "height_cm", label: "Height (cm)", min: 0.1, max: 300, step: "0.1" },
    { key: "weight_kg", label: "Weight (kg)", min: 0.1, max: 700, step: "0.1" },
    {
      key: "blood_glucose",
      label: "Blood Glucose",
      min: 0,
      max: 2000,
      step: "0.1",
    },
  ];

  return (
    <div className="mx-auto max-w-7xl space-y-8 p-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Patient Vitals</h1>
        <p className="mt-1 text-sm text-gray-500">
          Record and review patient vital signs.
        </p>
      </div>

      {error && (
        <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {message && (
        <div className="rounded-lg bg-green-50 p-3 text-sm text-green-700">
          {message}
        </div>
      )}

      <section className="rounded-xl border bg-white p-6 shadow-sm">
        <h2 className="mb-5 text-lg font-semibold">Record New Vitals</h2>

        <form onSubmit={submitVitals} className="space-y-5">
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-sm font-medium">
                Patient ID
              </label>
              <input
                required
                value={form.patient_id}
                onChange={(e) => updateField("patient_id", e.target.value)}
                className="w-full rounded-lg border px-3 py-2"
                placeholder="Patient ObjectId"
              />
            </div>

            <div>
              <label className="mb-1 block text-sm font-medium">
                Encounter ID
              </label>
              <input
                required
                value={form.encounter_id}
                onChange={(e) => updateField("encounter_id", e.target.value)}
                className="w-full rounded-lg border px-3 py-2"
                placeholder="Encounter ObjectId"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {fields.map((field) => (
              <div key={field.key}>
                <label className="mb-1 block text-sm font-medium">
                  {field.label}
                </label>
                <input
                  type="number"
                  required={field.required}
                  min={field.min}
                  max={field.max}
                  step={field.step ?? "1"}
                  value={form[field.key]}
                  onChange={(e) => updateField(field.key, e.target.value)}
                  className="w-full rounded-lg border px-3 py-2"
                />
              </div>
            ))}
          </div>

          <div>
            <label className="mb-1 block text-sm font-medium">Notes</label>
            <textarea
              value={form.notes}
              onChange={(e) => updateField("notes", e.target.value)}
              maxLength={2000}
              rows={3}
              className="w-full rounded-lg border px-3 py-2"
            />
          </div>

          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-blue-600 px-5 py-2.5 font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {saving ? "Saving..." : "Record Vitals"}
          </button>
        </form>
      </section>

      <section className="rounded-xl border bg-white p-6 shadow-sm">
        <h2 className="mb-5 text-lg font-semibold">Vitals History</h2>

        <form
          onSubmit={loadHistory}
          className="mb-6 flex flex-col gap-3 sm:flex-row"
        >
          <input
            required
            value={historyEncounterId}
            onChange={(e) => setHistoryEncounterId(e.target.value)}
            placeholder="Enter Encounter ID"
            className="flex-1 rounded-lg border px-3 py-2"
          />
          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-gray-800 px-5 py-2.5 text-white hover:bg-gray-900 disabled:opacity-50"
          >
            {loading ? "Loading..." : "Load History"}
          </button>
        </form>

        {records.length === 0 ? (
          <p className="text-sm text-gray-500">No vitals records loaded.</p>
        ) : (
          <div className="space-y-4">
            {records.map((record) => (
              <div key={record.id} className="rounded-lg border p-4">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-semibold">
                    BP: {record.systolic_bp}/{record.diastolic_bp} mmHg
                  </h3>
                  <span className="text-xs text-gray-500">
                    {new Date(record.recorded_at).toLocaleString()}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-3 text-sm md:grid-cols-4">
                  <p>Heart rate: {record.heart_rate} bpm</p>
                  <p>Temperature: {record.temperature} °C</p>
                  <p>Respiratory rate: {record.respiratory_rate}</p>
                  <p>Oxygen saturation: {record.oxygen_saturation}%</p>
                  <p>Height: {record.height_cm ?? "—"} cm</p>
                  <p>Weight: {record.weight_kg ?? "—"} kg</p>
                  <p>BMI: {record.bmi ?? "—"}</p>
                  <p>Blood glucose: {record.blood_glucose ?? "—"}</p>
                </div>

                {record.notes && (
                  <p className="mt-3 border-t pt-3 text-sm text-gray-600">
                    Notes: {record.notes}
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
