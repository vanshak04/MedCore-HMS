import { useCallback, useEffect, useState } from "react";
import { useApi } from "../hooks/useApi";
import type { FormEvent } from "react";

type EmergencyContact = {
  name: string;
  relationship: string;
  phone_number: string;
};

type Patient = {
  id: string;
  patient_number: string;
  full_name: string;
  date_of_birth: string;
  gender: "male" | "female" | "other";
  blood_group?: string | null;
  phone_number: string;
  email?: string | null;
  address: string;
  emergency_contact: EmergencyContact;
  created_at: string;
};

type PatientForm = {
  full_name: string;
  date_of_birth: string;
  gender: "male" | "female" | "other";
  blood_group: string;
  phone_number: string;
  email: string;
  address: string;
  emergency_contact: EmergencyContact;
};

const initialForm: PatientForm = {
  full_name: "",
  date_of_birth: "",
  gender: "male",
  blood_group: "",
  phone_number: "",
  email: "",
  address: "",
  emergency_contact: {
    name: "",
    relationship: "",
    phone_number: "",
  },
};

export default function PatientManagement() {
  const { request } = useApi();

  const [patients, setPatients] = useState<Patient[]>([]);
  const [form, setForm] = useState<PatientForm>(initialForm);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [selectedPatient, setSelectedPatient] = useState<Patient | null>(null);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const loadPatients = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const params = new URLSearchParams({
        page: String(page),
        limit: "10",
      });

      if (search.trim()) {
        params.set("search", search.trim());
      }

      const response = await request(`/patients/?${params.toString()}`);

      if (!response.ok) {
        throw new Error("Unable to load patients.");
      }

      const data = await response.json();

      setPatients(
        (data.patients ?? []).map((patient: Patient & { _id?: string }) => ({
          ...patient,
          id: patient.id ?? patient._id ?? "",
        })),
      );
      setTotalPages(data.total_pages ?? 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }, [request, page, search]);

  useEffect(() => {
    const timeout = window.setTimeout(() => {
      void loadPatients();
    }, 300);

    return () => window.clearTimeout(timeout);
  }, [loadPatients]);

  const updateField = (field: keyof PatientForm, value: string) => {
    setForm((previous) => ({ ...previous, [field]: value }));
  };

  const updateEmergencyContact = (
    field: keyof EmergencyContact,
    value: string,
  ) => {
    setForm((previous) => ({
      ...previous,
      emergency_contact: {
        ...previous.emergency_contact,
        [field]: value,
      },
    }));
  };

  const resetForm = () => {
    setForm(initialForm);
    setEditingId(null);
    setShowForm(false);
  };

  const submitPatient = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    setMessage("");

    const payload = {
      ...form,
      blood_group: form.blood_group || null,
      email: form.email.trim() || null,
    };

    try {
      const response = await request(
        editingId ? `/patients/${editingId}` : "/patients/",
        {
          method: editingId ? "PATCH" : "POST",
          body: JSON.stringify(payload),
        },
      );

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(data.detail || "Unable to save patient.");
      }

      setMessage(
        editingId
          ? "Patient updated successfully."
          : "Patient registered successfully.",
      );
      resetForm();
      setPage(1);
      await loadPatients();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to save patient.");
    } finally {
      setSaving(false);
    }
  };

  const editPatient = (patient: Patient) => {
    setForm({
      full_name: patient.full_name,
      date_of_birth: patient.date_of_birth,
      gender: patient.gender,
      blood_group: patient.blood_group ?? "",
      phone_number: patient.phone_number,
      email: patient.email ?? "",
      address: patient.address,
      emergency_contact: patient.emergency_contact,
    });

    setEditingId(patient.id);
    setShowForm(true);
    setSelectedPatient(null);
  };

  const archivePatient = async (patient: Patient) => {
    if (!window.confirm(`Archive ${patient.full_name}?`)) {
      return;
    }

    setError("");
    setMessage("");

    try {
      const response = await request(`/patients/${patient.id}`, {
        method: "DELETE",
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(data.detail || "Unable to archive patient.");
      }

      setMessage("Patient archived successfully.");
      setSelectedPatient(null);
      await loadPatients();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to archive patient.",
      );
    }
  };

  const inputClass =
    "w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100";

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">
            Patient Management
          </h2>
          <p className="mt-1 text-sm text-gray-500">
            Register, search and manage hospital patients.
          </p>
        </div>

        <button
          onClick={() => {
            resetForm();
            setShowForm(true);
          }}
          className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-700"
        >
          Register Patient
        </button>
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

      <div className="rounded-xl border border-gray-200 bg-white p-4">
        <input
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            setPage(1);
          }}
          placeholder="Search patients..."
          className={inputClass}
        />
      </div>

      {showForm && (
        <form
          onSubmit={submitPatient}
          className="space-y-5 rounded-xl border border-gray-200 bg-white p-6"
        >
          <h3 className="text-lg font-semibold text-gray-900">
            {editingId ? "Edit Patient" : "Register New Patient"}
          </h3>

          <div className="grid gap-4 md:grid-cols-2">
            <label className="space-y-1 text-sm font-medium text-gray-700">
              Full name
              <input
                required
                minLength={2}
                maxLength={100}
                className={inputClass}
                value={form.full_name}
                onChange={(e) => updateField("full_name", e.target.value)}
              />
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              Date of birth
              <input
                required
                type="date"
                max={(() => {
                  const yesterday = new Date();
                  yesterday.setDate(yesterday.getDate() - 1);
                  const year = yesterday.getFullYear();
                  const month = String(yesterday.getMonth() + 1).padStart(
                    2,
                    "0",
                  );
                  const day = String(yesterday.getDate()).padStart(2, "0");
                  return `${year}-${month}-${day}`;
                })()}
                className={inputClass}
                value={form.date_of_birth}
                onChange={(e) => updateField("date_of_birth", e.target.value)}
              />
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              Gender
              <select
                className={inputClass}
                value={form.gender}
                onChange={(e) => updateField("gender", e.target.value)}
              >
                <option value="male">Male</option>
                <option value="female">Female</option>
                <option value="other">Other</option>
              </select>
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              Blood group
              <select
                className={inputClass}
                value={form.blood_group}
                onChange={(e) => updateField("blood_group", e.target.value)}
              >
                <option value="">Not specified</option>
                {["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].map(
                  (group) => (
                    <option key={group} value={group}>
                      {group}
                    </option>
                  ),
                )}
              </select>
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              Phone number
              <input
                required
                type="tel"
                className={inputClass}
                value={form.phone_number}
                onChange={(e) => updateField("phone_number", e.target.value)}
              />
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              Email
              <input
                type="email"
                className={inputClass}
                value={form.email}
                onChange={(e) => updateField("email", e.target.value)}
              />
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700 md:col-span-2">
              Address
              <textarea
                required
                minLength={5}
                maxLength={250}
                rows={2}
                className={inputClass}
                value={form.address}
                onChange={(e) => updateField("address", e.target.value)}
              />
            </label>
          </div>

          <div className="space-y-3 border-t pt-5">
            <h4 className="font-semibold text-gray-900">Emergency Contact</h4>

            <div className="grid gap-4 md:grid-cols-3">
              <label className="space-y-1 text-sm text-gray-700">
                Name
                <input
                  required
                  minLength={2}
                  className={inputClass}
                  value={form.emergency_contact.name}
                  onChange={(e) =>
                    updateEmergencyContact("name", e.target.value)
                  }
                />
              </label>

              <label className="space-y-1 text-sm text-gray-700">
                Relationship
                <input
                  required
                  minLength={2}
                  className={inputClass}
                  value={form.emergency_contact.relationship}
                  onChange={(e) =>
                    updateEmergencyContact("relationship", e.target.value)
                  }
                />
              </label>

              <label className="space-y-1 text-sm text-gray-700">
                Phone number
                <input
                  required
                  type="tel"
                  className={inputClass}
                  value={form.emergency_contact.phone_number}
                  onChange={(e) =>
                    updateEmergencyContact("phone_number", e.target.value)
                  }
                />
              </label>
            </div>
          </div>

          <div className="flex flex-wrap gap-3">
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
            >
              {saving
                ? "Saving..."
                : editingId
                  ? "Update Patient"
                  : "Register Patient"}
            </button>

            <button
              type="button"
              onClick={resetForm}
              className="rounded-lg border border-gray-300 px-5 py-2.5 text-sm font-medium text-gray-700"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      <div className="overflow-hidden rounded-xl border border-gray-200 bg-white">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-50 text-gray-600">
              <tr>
                <th className="px-5 py-4">Patient</th>
                <th className="px-5 py-4">Patient ID</th>
                <th className="px-5 py-4">Gender</th>
                <th className="px-5 py-4">Phone</th>
                <th className="px-5 py-4">Blood Group</th>
                <th className="px-5 py-4">Actions</th>
              </tr>
            </thead>

            <tbody className="divide-y divide-gray-100">
              {loading ? (
                <tr>
                  <td
                    colSpan={6}
                    className="px-5 py-10 text-center text-gray-500"
                  >
                    Loading patients...
                  </td>
                </tr>
              ) : patients.length === 0 ? (
                <tr>
                  <td
                    colSpan={6}
                    className="px-5 py-10 text-center text-gray-500"
                  >
                    No patients found.
                  </td>
                </tr>
              ) : (
                patients.map((patient) => (
                  <tr key={patient.id} className="hover:bg-gray-50">
                    <td className="px-5 py-4 font-medium text-gray-900">
                      {patient.full_name}
                    </td>
                    <td className="px-5 py-4 text-gray-600">
                      {patient.patient_number}
                    </td>
                    <td className="px-5 py-4 capitalize text-gray-600">
                      {patient.gender}
                    </td>
                    <td className="px-5 py-4 text-gray-600">
                      {patient.phone_number}
                    </td>
                    <td className="px-5 py-4 text-gray-600">
                      {patient.blood_group || "—"}
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex flex-wrap gap-3">
                        <button
                          onClick={() => setSelectedPatient(patient)}
                          className="font-medium text-blue-600 hover:underline"
                        >
                          View
                        </button>
                        <button
                          onClick={() => editPatient(patient)}
                          className="font-medium text-gray-700 hover:underline"
                        >
                          Edit
                        </button>
                        <button
                          onClick={() => void archivePatient(patient)}
                          className="font-medium text-red-600 hover:underline"
                        >
                          Archive
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between border-t px-5 py-4">
          <span className="text-sm text-gray-500">
            Page {page} of {totalPages}
          </span>

          <div className="flex gap-2">
            <button
              disabled={page <= 1 || loading}
              onClick={() => setPage((current) => current - 1)}
              className="rounded-lg border px-4 py-2 text-sm disabled:opacity-40"
            >
              Previous
            </button>
            <button
              disabled={page >= totalPages || loading}
              onClick={() => setPage((current) => current + 1)}
              className="rounded-lg border px-4 py-2 text-sm disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </div>

      {selectedPatient && (
        <div className="rounded-xl border border-gray-200 bg-white p-6">
          <div className="flex items-center justify-between gap-3">
            <h3 className="text-lg font-semibold">Patient Details</h3>
            <button
              onClick={() => setSelectedPatient(null)}
              className="text-sm text-gray-500 hover:text-gray-900"
            >
              Close
            </button>
          </div>

          <div className="mt-4 grid gap-4 text-sm sm:grid-cols-2">
            <p>
              <strong>Name:</strong> {selectedPatient.full_name}
            </p>
            <p>
              <strong>Patient ID:</strong> {selectedPatient.patient_number}
            </p>
            <p>
              <strong>Date of birth:</strong> {selectedPatient.date_of_birth}
            </p>
            <p>
              <strong>Gender:</strong> {selectedPatient.gender}
            </p>
            <p>
              <strong>Phone:</strong> {selectedPatient.phone_number}
            </p>
            <p>
              <strong>Email:</strong> {selectedPatient.email || "—"}
            </p>
            <p>
              <strong>Blood group:</strong> {selectedPatient.blood_group || "—"}
            </p>
            <p>
              <strong>Address:</strong> {selectedPatient.address}
            </p>
            <p>
              <strong>Emergency contact:</strong>{" "}
              {selectedPatient.emergency_contact.name}
            </p>
            <p>
              <strong>Emergency phone:</strong>{" "}
              {selectedPatient.emergency_contact.phone_number}
            </p>
          </div>
        </div>
      )}
    </section>
  );
}
