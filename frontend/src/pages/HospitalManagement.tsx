import { useState } from "react";
import type { FormEvent } from "react";
import { useApi } from "../hooks/useApi";

type HospitalForm = {
  name: string;
  registration_number: string;
  email: string;
  phone_number: string;
  address: string;
};

type Hospital = {
  id: string;
  name: string;
  registration_number: string;
  email: string;
  phone_number: string;
  address: string;
  status: "pending" | "active" | "inactive" | "suspended";
};

const initialForm: HospitalForm = {
  name: "",
  registration_number: "",
  email: "",
  phone_number: "",
  address: "",
};

export default function HospitalManagement() {
  const { request } = useApi();

  const [form, setForm] = useState<HospitalForm>(initialForm);
  const [hospitalId, setHospitalId] = useState("");
  const [createdHospital, setCreatedHospital] = useState<Hospital | null>(null);
  const [loading, setLoading] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const inputClass =
    "w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100";

  const updateField = (field: keyof HospitalForm, value: string) => {
    setForm((previous) => ({
      ...previous,
      [field]: value,
    }));
  };

  const createHospital = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setLoading(true);
    setError("");
    setMessage("");
    setCreatedHospital(null);

    try {
      const response = await request("/hospitals/", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          registration_number: form.registration_number.trim().toUpperCase(),
        }),
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(data.detail || "Unable to register hospital.");
      }

      const hospital = {
        ...data,
        id: data.id ?? data._id,
      };

      setCreatedHospital(hospital);
      setHospitalId(hospital.id);
      setMessage(
        "Hospital registered successfully. It is awaiting verification.",
      );
      setForm(initialForm);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to register hospital.",
      );
    } finally {
      setLoading(false);
    }
  };

  const verifyHospital = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!hospitalId.trim()) {
      setError("Enter a hospital ID.");
      return;
    }

    setVerifying(true);
    setError("");
    setMessage("");

    try {
      const response = await request(`/hospitals/${hospitalId.trim()}/verify`, {
        method: "PATCH",
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(data.detail || "Unable to verify hospital.");
      }

      setMessage("Hospital verified successfully.");
      setCreatedHospital((previous) =>
        previous ? { ...previous, status: "active" } : previous,
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to verify hospital.",
      );
    } finally {
      setVerifying(false);
    }
  };

  return (
    <section className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-gray-900">
          Hospital Administration
        </h2>
        <p className="mt-1 text-sm text-gray-500">
          Register hospitals and manage their verification status.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {message && (
        <div className="rounded-lg border border-green-200 bg-green-50 p-3 text-sm text-green-700">
          {message}
        </div>
      )}

      {createdHospital && (
        <div className="rounded-xl border border-gray-200 bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm text-gray-500">
                Recently registered hospital
              </p>
              <h3 className="mt-1 text-lg font-semibold text-gray-900">
                {createdHospital.name}
              </h3>
            </div>

            <span
              className={`rounded-full px-3 py-1 text-xs font-semibold ${
                createdHospital.status === "active"
                  ? "bg-green-100 text-green-700"
                  : "bg-amber-100 text-amber-700"
              }`}
            >
              {createdHospital.status}
            </span>
          </div>

          <div className="mt-4 space-y-2 text-sm text-gray-600">
            <p>
              <strong>Registration number:</strong>{" "}
              {createdHospital.registration_number}
            </p>
            <p>
              <strong>Email:</strong> {createdHospital.email}
            </p>
            <p>
              <strong>Hospital ID:</strong> {createdHospital.id}
            </p>
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <form
          onSubmit={createHospital}
          className="space-y-5 rounded-xl border border-gray-200 bg-white p-6"
        >
          <div>
            <h3 className="text-lg font-semibold text-gray-900">
              Register Hospital
            </h3>
            <p className="mt-1 text-sm text-gray-500">
              New hospitals are created with pending status.
            </p>
          </div>

          <label className="block space-y-1 text-sm font-medium text-gray-700">
            Hospital name
            <input
              required
              minLength={2}
              maxLength={100}
              className={inputClass}
              value={form.name}
              onChange={(event) => updateField("name", event.target.value)}
              placeholder="Enter hospital name"
            />
          </label>

          <label className="block space-y-1 text-sm font-medium text-gray-700">
            Registration number
            <input
              required
              minLength={2}
              maxLength={50}
              className={inputClass}
              value={form.registration_number}
              onChange={(event) =>
                updateField("registration_number", event.target.value)
              }
              placeholder="Enter registration number"
            />
          </label>

          <label className="block space-y-1 text-sm font-medium text-gray-700">
            Hospital email
            <input
              required
              type="email"
              className={inputClass}
              value={form.email}
              onChange={(event) => updateField("email", event.target.value)}
              placeholder="hospital@example.com"
            />
          </label>

          <label className="block space-y-1 text-sm font-medium text-gray-700">
            Phone number
            <input
              required
              type="tel"
              className={inputClass}
              value={form.phone_number}
              onChange={(event) =>
                updateField("phone_number", event.target.value)
              }
              placeholder="Enter phone number"
            />
          </label>

          <label className="block space-y-1 text-sm font-medium text-gray-700">
            Address
            <textarea
              required
              minLength={5}
              maxLength={250}
              rows={3}
              className={inputClass}
              value={form.address}
              onChange={(event) => updateField("address", event.target.value)}
              placeholder="Enter hospital address"
            />
          </label>

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? "Registering..." : "Register Hospital"}
          </button>
        </form>

        <form
          onSubmit={verifyHospital}
          className="space-y-5 rounded-xl border border-gray-200 bg-white p-6"
        >
          <div>
            <h3 className="text-lg font-semibold text-gray-900">
              Verify Hospital
            </h3>
            <p className="mt-1 text-sm text-gray-500">
              Activate a hospital using its registered hospital ID.
            </p>
          </div>

          <label className="block space-y-1 text-sm font-medium text-gray-700">
            Hospital ID
            <input
              required
              className={inputClass}
              value={hospitalId}
              onChange={(event) => setHospitalId(event.target.value)}
              placeholder="Paste hospital ID"
            />
          </label>

          <button
            type="submit"
            disabled={verifying}
            className="w-full rounded-lg bg-green-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-green-700 disabled:opacity-50"
          >
            {verifying ? "Verifying..." : "Verify Hospital"}
          </button>

          <p className="text-xs leading-5 text-gray-500">
            Verification changes a pending hospital to active. Only users
            authorized by the backend can perform this operation.
          </p>
        </form>
      </div>
    </section>
  );
}
