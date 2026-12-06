import { useState, type SyntheticEvent } from "react";
import { apiRequest } from "../services/api";
import { useAuth } from "../context/AuthContext";

type Medicine = {
  medicine_id: string;
  medicine_name: string;
  generic_name: string;
  form: "tablet" | "capsule" | "syrup" | "injection" | "topical";
  available_quantity: number;
};

type PrescriptionMedicine = {
  medicine_id: string;
  medicine_name: string;
  form?: Medicine["form"];
  strength: string;
  dosage: string;
  frequency: "OD" | "BD" | "TDS" | "QID" | "SOS";
  duration_days: number;
  quantity: number;
  instructions: string | null;
  dispensed_quantity?: number;
};

type Prescription = {
  id: string;
  patient_id: string;
  encounter_id: string;
  doctor_id: string;
  medicines: PrescriptionMedicine[];
  notes: string | null;
  status:
    | "pending"
    | "verified"
    | "partially_dispensed"
    | "dispensed"
    | "cancelled";
  created_at: string;
  updated_at: string;
};

const emptyMedicine: PrescriptionMedicine = {
  medicine_id: "",
  medicine_name: "",
  form: "tablet",
  strength: "",
  dosage: "",
  frequency: "OD",
  duration_days: 1,
  quantity: 1,
  instructions: "",
};

export default function Prescriptions() {
  const { user, accessToken, refreshAccessToken } = useAuth();

  const [patientId, setPatientId] = useState("");
  const [encounterId, setEncounterId] = useState("");
  const [notes, setNotes] = useState("");
  const [medicines, setMedicines] = useState<PrescriptionMedicine[]>([
    { ...emptyMedicine },
  ]);

  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<Medicine[]>([]);
  const [selectedIndex, setSelectedIndex] = useState(0);

  const [prescriptionId, setPrescriptionId] = useState("");
  const [prescription, setPrescription] = useState<Prescription | null>(null);

  const [dispenseIndex, setDispenseIndex] = useState(0);
  const [dispenseQuantity, setDispenseQuantity] = useState("1");
  const [editing, setEditing] = useState(false);

  const [loading, setLoading] = useState(false);
  const [searching, setSearching] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const role = user?.role;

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

  const updateMedicine = (
    index: number,
    field: keyof PrescriptionMedicine,
    value: string | number,
  ) => {
    setMedicines((previous) =>
      previous.map((medicine, i) =>
        i === index ? { ...medicine, [field]: value } : medicine,
      ),
    );
  };

  const searchMedicines = async () => {
    if (searchQuery.trim().length < 2) {
      setError("Enter at least two characters to search.");
      return;
    }

    setError("");
    setSearching(true);

    try {
      const results = await request(
        `/pharmacy/medicines/search?q=${encodeURIComponent(searchQuery.trim())}`,
      );
      setSearchResults(Array.isArray(results) ? results : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Medicine search failed.");
      setSearchResults([]);
    } finally {
      setSearching(false);
    }
  };

  const selectMedicine = (medicine: Medicine) => {
    setMedicines((previous) =>
      previous.map((item, index) =>
        index === selectedIndex
          ? {
              ...item,
              medicine_id: medicine.medicine_id,
              medicine_name: medicine.medicine_name,
              form: medicine.form,
            }
          : item,
      ),
    );

    setSearchResults([]);
    setSearchQuery("");
    setMessage(`${medicine.medicine_name} selected.`);
  };

  const addMedicine = () => {
    if (medicines.length >= 30) {
      setError("A prescription can contain a maximum of 30 medicines.");
      return;
    }

    setMedicines((previous) => [...previous, { ...emptyMedicine }]);
    setSelectedIndex(medicines.length);
    setError("");
  };

  const removeMedicine = (index: number) => {
    if (medicines.length === 1) {
      setError("A prescription must contain at least one medicine.");
      return;
    }

    setMedicines((previous) => previous.filter((_, i) => i !== index));
    setError("");
  };

  const updatePrescriptionMedicine = (
    index: number,
    field: keyof PrescriptionMedicine,
    value: string | number,
  ) => {
    setPrescription((previous) => {
      if (!previous) return previous;

      return {
        ...previous,
        medicines: previous.medicines.map((medicine, medicineIndex) =>
          medicineIndex === index ? { ...medicine, [field]: value } : medicine,
        ),
      };
    });
  };

  const createPrescription = async (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    setMessage("");

    if (medicines.some((medicine) => !medicine.medicine_id)) {
      setError("Select an inventory medicine for every medicine entry.");
      return;
    }

    if (
      medicines.some(
        (medicine) => !medicine.strength.trim() || !medicine.dosage.trim(),
      )
    ) {
      setError("Enter the strength and dosage for every medicine.");
      return;
    }

    setSaving(true);

    const payload = {
      patient_id: patientId.trim(),
      encounter_id: encounterId.trim(),
      notes: notes.trim() || null,
      medicines: medicines.map((medicine) => ({
        medicine_id: medicine.medicine_id,
        medicine_name: medicine.medicine_name,
        strength: medicine.strength.trim(),
        dosage: medicine.dosage.trim(),
        frequency: medicine.frequency,
        duration_days: Number(medicine.duration_days),
        quantity: Number(medicine.quantity),
        instructions: medicine.instructions?.trim() || null,
      })),
    };

    try {
      const result = await request("/prescriptions/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      setPrescription(result);
      setPrescriptionId(result.id);
      setMessage("Prescription created successfully.");
      setPatientId("");
      setEncounterId("");
      setNotes("");
      setMedicines([{ ...emptyMedicine }]);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to create prescription.",
      );
    } finally {
      setSaving(false);
    }
  };

  const loadPrescriptionById = async (id: string) => {
    const result = await request(`/prescriptions/${id}`);
    setPrescription(result);
    setPrescriptionId(id);
    setEditing(false);
    return result;
  };

  const loadPrescription = async (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    setMessage("");
    setLoading(true);

    try {
      await loadPrescriptionById(prescriptionId.trim());
    } catch (err) {
      setPrescription(null);
      setError(
        err instanceof Error ? err.message : "Unable to load prescription.",
      );
    } finally {
      setLoading(false);
    }
  };

  const updatePrescription = async () => {
    if (!prescription) return;

    setError("");
    setMessage("");
    setSaving(true);

    try {
      const result = await request(`/prescriptions/${prescription.id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          medicines: prescription.medicines.map((medicine) => ({
            medicine_id: medicine.medicine_id,
            medicine_name: medicine.medicine_name,
            strength: medicine.strength,
            dosage: medicine.dosage,
            frequency: medicine.frequency,
            duration_days: medicine.duration_days,
            quantity: medicine.quantity,
            instructions: medicine.instructions || null,
          })),
        }),
      });

      setPrescription(result);
      setEditing(false);
      setMessage("Prescription updated successfully.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to update prescription.",
      );
    } finally {
      setSaving(false);
    }
  };

  const verifyPrescription = async () => {
    if (!prescription) return;

    setError("");
    setMessage("");
    setSaving(true);

    try {
      const result = await request(`/prescriptions/${prescription.id}/verify`, {
        method: "PATCH",
      });
      setPrescription(result);
      setMessage("Prescription verified successfully.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to verify prescription.",
      );
    } finally {
      setSaving(false);
    }
  };

  const dispenseMedicine = async () => {
    if (!prescription) return;

    const quantity = Number(dispenseQuantity);

    if (!Number.isInteger(quantity) || quantity <= 0) {
      setError("Enter a valid dispensing quantity.");
      return;
    }

    setError("");
    setMessage("");
    setSaving(true);

    try {
      const params = new URLSearchParams({
        medicine_index: String(dispenseIndex),
        quantity: String(quantity),
      });

      const result = await request(
        `/prescriptions/${prescription.id}/dispense?${params.toString()}`,
        { method: "PATCH" },
      );

      setPrescription(result);
      setMessage("Medicine dispensed successfully.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to dispense medicine.",
      );
    } finally {
      setSaving(false);
    }
  };

  const downloadPdf = async () => {
    if (!prescriptionId.trim()) {
      setError("Enter a prescription ID first.");
      return;
    }

    setError("");
    setMessage("");

    try {
      const response = await apiRequest(
        `/prescriptions/${prescriptionId.trim()}/pdf`,
        {
          accessToken,
          refreshAccessToken,
        },
      );

      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : "Unable to download prescription PDF.",
        );
      }

      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");

      link.href = url;
      link.download = `prescription_${prescriptionId.trim()}.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);

      setMessage("Prescription PDF downloaded.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "PDF download failed.");
    }
  };

  const canCreate = role === "doctor";
  const canVerify = role === "pharmacist";
  const canDownload = role === "doctor" || role === "patient";
  const canLoad = role === "doctor" || role === "pharmacist";

  return (
    <div className="mx-auto max-w-7xl space-y-8 p-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">
          Prescription Management
        </h1>
        <p className="mt-1 text-sm text-gray-500">
          Create, review, verify and dispense prescriptions.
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

      {canCreate && (
        <section className="rounded-xl border bg-white p-6 shadow-sm">
          <h2 className="mb-5 text-lg font-semibold">Create Prescription</h2>

          <form onSubmit={createPrescription} className="space-y-6">
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label className="mb-1 block text-sm font-medium">
                  Patient ID
                </label>
                <input
                  required
                  value={patientId}
                  onChange={(e) => setPatientId(e.target.value)}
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
                  value={encounterId}
                  onChange={(e) => setEncounterId(e.target.value)}
                  className="w-full rounded-lg border px-3 py-2"
                  placeholder="Open encounter ObjectId"
                />
              </div>
            </div>

            {medicines.map((medicine, index) => (
              <div key={index} className="space-y-4 rounded-lg border p-4">
                <div className="flex items-center justify-between">
                  <h3 className="font-semibold">Medicine {index + 1}</h3>
                  <button
                    type="button"
                    onClick={() => removeMedicine(index)}
                    className="text-sm text-red-600 hover:underline"
                  >
                    Remove
                  </button>
                </div>

                <div>
                  <label className="mb-1 block text-sm font-medium">
                    Search Inventory
                  </label>
                  <div className="flex flex-col gap-2 sm:flex-row">
                    <input
                      value={selectedIndex === index ? searchQuery : ""}
                      onFocus={() => setSelectedIndex(index)}
                      onChange={(e) => {
                        setSelectedIndex(index);
                        setSearchQuery(e.target.value);
                      }}
                      className="flex-1 rounded-lg border px-3 py-2"
                      placeholder="Medicine or generic name"
                    />
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedIndex(index);
                        searchMedicines();
                      }}
                      disabled={searching}
                      className="rounded-lg bg-gray-800 px-4 py-2 text-white disabled:opacity-50"
                    >
                      {searching && selectedIndex === index
                        ? "Searching..."
                        : "Search"}
                    </button>
                  </div>

                  {selectedIndex === index && searchResults.length > 0 && (
                    <div className="mt-2 max-h-52 overflow-y-auto rounded-lg border">
                      {searchResults.map((result) => (
                        <button
                          key={result.medicine_id}
                          type="button"
                          onClick={() => selectMedicine(result)}
                          className="flex w-full items-center justify-between border-b px-3 py-3 text-left last:border-b-0 hover:bg-gray-50"
                        >
                          <span>
                            <span className="block font-medium">
                              {result.medicine_name}
                            </span>
                            <span className="text-xs text-gray-500">
                              {result.generic_name} · {result.form}
                            </span>
                          </span>
                          <span className="text-xs text-gray-600">
                            Stock: {result.available_quantity}
                          </span>
                        </button>
                      ))}
                    </div>
                  )}

                  <p className="mt-2 text-sm text-gray-600">
                    Selected: {medicine.medicine_name || "No medicine selected"}
                  </p>
                </div>

                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  <div>
                    <label className="mb-1 block text-sm font-medium">
                      Form
                    </label>
                    <select
                      value={medicine.form}
                      onChange={(e) =>
                        updateMedicine(index, "form", e.target.value)
                      }
                      className="w-full rounded-lg border px-3 py-2"
                    >
                      <option value="tablet">Tablet</option>
                      <option value="capsule">Capsule</option>
                      <option value="syrup">Syrup</option>
                      <option value="injection">Injection</option>
                      <option value="topical">Topical</option>
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-sm font-medium">
                      Strength
                    </label>
                    <input
                      required
                      value={medicine.strength}
                      onChange={(e) =>
                        updateMedicine(index, "strength", e.target.value)
                      }
                      className="w-full rounded-lg border px-3 py-2"
                      placeholder="e.g. 500 mg"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-sm font-medium">
                      Dosage
                    </label>
                    <input
                      required
                      value={medicine.dosage}
                      onChange={(e) =>
                        updateMedicine(index, "dosage", e.target.value)
                      }
                      className="w-full rounded-lg border px-3 py-2"
                      placeholder="e.g. 1 tablet"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-sm font-medium">
                      Frequency
                    </label>
                    <select
                      value={medicine.frequency}
                      onChange={(e) =>
                        updateMedicine(index, "frequency", e.target.value)
                      }
                      className="w-full rounded-lg border px-3 py-2"
                    >
                      <option value="OD">OD</option>
                      <option value="BD">BD</option>
                      <option value="TDS">TDS</option>
                      <option value="QID">QID</option>
                      <option value="SOS">SOS</option>
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-sm font-medium">
                      Duration (days)
                    </label>
                    <input
                      type="number"
                      required
                      min={1}
                      max={365}
                      value={medicine.duration_days}
                      onChange={(e) =>
                        updateMedicine(
                          index,
                          "duration_days",
                          Number(e.target.value),
                        )
                      }
                      className="w-full rounded-lg border px-3 py-2"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-sm font-medium">
                      Quantity
                    </label>
                    <input
                      type="number"
                      required
                      min={1}
                      max={1000}
                      value={medicine.quantity}
                      onChange={(e) =>
                        updateMedicine(
                          index,
                          "quantity",
                          Number(e.target.value),
                        )
                      }
                      className="w-full rounded-lg border px-3 py-2"
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1 block text-sm font-medium">
                    Instructions
                  </label>
                  <input
                    value={medicine.instructions ?? ""}
                    onChange={(e) =>
                      updateMedicine(index, "instructions", e.target.value)
                    }
                    maxLength={500}
                    className="w-full rounded-lg border px-3 py-2"
                    placeholder="e.g. Take after meals"
                  />
                </div>
              </div>
            ))}

            <button
              type="button"
              onClick={addMedicine}
              className="rounded-lg border border-blue-600 px-4 py-2 text-blue-600 hover:bg-blue-50"
            >
              Add Another Medicine
            </button>

            <div>
              <label className="mb-1 block text-sm font-medium">
                Prescription Notes
              </label>
              <textarea
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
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
              {saving ? "Creating..." : "Create Prescription"}
            </button>
          </form>
        </section>
      )}

      <section className="rounded-xl border bg-white p-6 shadow-sm">
        <h2 className="mb-4 text-lg font-semibold">Find Prescription</h2>

        <form
          onSubmit={loadPrescription}
          className="flex flex-col gap-3 sm:flex-row"
        >
          <input
            required
            value={prescriptionId}
            onChange={(e) => setPrescriptionId(e.target.value)}
            className="flex-1 rounded-lg border px-3 py-2"
            placeholder="Enter prescription ID"
          />
          {canLoad && (
            <button
              type="submit"
              disabled={loading}
              className="rounded-lg bg-gray-800 px-5 py-2.5 text-white disabled:opacity-50"
            >
              {loading ? "Loading..." : "Load Prescription"}
            </button>
          )}
          {canDownload && (
            <button
              type="button"
              onClick={downloadPdf}
              className="rounded-lg border px-5 py-2.5 hover:bg-gray-50"
            >
              Download PDF
            </button>
          )}
        </form>
      </section>

      {prescription && (
        <section className="space-y-5 rounded-xl border bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold">Prescription Details</h2>
              <p className="mt-1 text-xs text-gray-500">
                ID: {prescription.id}
              </p>
            </div>
            <span className="rounded-full bg-gray-100 px-3 py-1 text-sm capitalize">
              {prescription.status.replaceAll("_", " ")}
            </span>
          </div>

          <div className="grid gap-3 text-sm sm:grid-cols-2">
            <p>Patient ID: {prescription.patient_id}</p>
            <p>Encounter ID: {prescription.encounter_id}</p>
            <p>Doctor ID: {prescription.doctor_id}</p>
            <p>Created: {new Date(prescription.created_at).toLocaleString()}</p>
          </div>

          <div className="space-y-3">
            <h3 className="font-semibold">Medicines</h3>

            {prescription.medicines.map((medicine, index) => (
              <div
                key={`${medicine.medicine_id}-${index}`}
                className="rounded-lg border p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="font-medium">{medicine.medicine_name}</h4>
                  <span className="text-xs capitalize text-gray-500">
                    {medicine.form}
                  </span>
                </div>

                <div className="mt-3 grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-3">
                  {editing &&
                  role === "doctor" &&
                  prescription.status === "pending" ? (
                    <>
                      <label className="space-y-1">
                        <span className="block font-medium">Strength</span>
                        <input
                          value={medicine.strength}
                          onChange={(e) =>
                            updatePrescriptionMedicine(
                              index,
                              "strength",
                              e.target.value,
                            )
                          }
                          className="w-full rounded-lg border px-3 py-2"
                          maxLength={50}
                        />
                      </label>
                      <label className="space-y-1">
                        <span className="block font-medium">Dosage</span>
                        <input
                          value={medicine.dosage}
                          onChange={(e) =>
                            updatePrescriptionMedicine(
                              index,
                              "dosage",
                              e.target.value,
                            )
                          }
                          className="w-full rounded-lg border px-3 py-2"
                          maxLength={100}
                        />
                      </label>
                      <label className="space-y-1">
                        <span className="block font-medium">Frequency</span>
                        <select
                          value={medicine.frequency}
                          onChange={(e) =>
                            updatePrescriptionMedicine(
                              index,
                              "frequency",
                              e.target.value,
                            )
                          }
                          className="w-full rounded-lg border px-3 py-2"
                        >
                          <option value="OD">OD</option>
                          <option value="BD">BD</option>
                          <option value="TDS">TDS</option>
                          <option value="QID">QID</option>
                          <option value="SOS">SOS</option>
                        </select>
                      </label>
                      <label className="space-y-1">
                        <span className="block font-medium">
                          Duration (days)
                        </span>
                        <input
                          type="number"
                          min={1}
                          max={365}
                          value={medicine.duration_days}
                          onChange={(e) =>
                            updatePrescriptionMedicine(
                              index,
                              "duration_days",
                              Number(e.target.value),
                            )
                          }
                          className="w-full rounded-lg border px-3 py-2"
                        />
                      </label>
                      <label className="space-y-1">
                        <span className="block font-medium">Quantity</span>
                        <input
                          type="number"
                          min={1}
                          max={1000}
                          value={medicine.quantity}
                          onChange={(e) =>
                            updatePrescriptionMedicine(
                              index,
                              "quantity",
                              Number(e.target.value),
                            )
                          }
                          className="w-full rounded-lg border px-3 py-2"
                        />
                      </label>
                      <label className="space-y-1">
                        <span className="block font-medium">Instructions</span>
                        <input
                          value={medicine.instructions ?? ""}
                          onChange={(e) =>
                            updatePrescriptionMedicine(
                              index,
                              "instructions",
                              e.target.value,
                            )
                          }
                          className="w-full rounded-lg border px-3 py-2"
                          maxLength={500}
                        />
                      </label>
                    </>
                  ) : (
                    <>
                      <p>Form: {medicine.form ?? "Not specified"}</p>
                      <p>Strength: {medicine.strength}</p>
                      <p>Dosage: {medicine.dosage}</p>
                      <p>Frequency: {medicine.frequency}</p>
                      <p>Duration: {medicine.duration_days} days</p>
                      <p>Prescribed: {medicine.quantity}</p>
                      <p>Dispensed: {medicine.dispensed_quantity ?? 0}</p>
                    </>
                  )}
                </div>

                {!editing && medicine.instructions && (
                  <p className="mt-2 text-sm text-gray-600">
                    Instructions: {medicine.instructions}
                  </p>
                )}
              </div>
            ))}
          </div>

          {prescription.notes ? (
            <p className="text-sm text-gray-600">Notes: {prescription.notes}</p>
          ) : null}

          {role === "doctor" && prescription.status === "pending" && (
            <div className="flex flex-wrap gap-3">
              {!editing ? (
                <button
                  type="button"
                  onClick={() => setEditing(true)}
                  className="rounded-lg border border-blue-600 px-5 py-2.5 text-blue-700"
                >
                  Edit Prescription
                </button>
              ) : (
                <>
                  <button
                    type="button"
                    onClick={updatePrescription}
                    disabled={saving}
                    className="rounded-lg bg-blue-600 px-5 py-2.5 text-white disabled:opacity-50"
                  >
                    {saving ? "Saving..." : "Save Prescription Changes"}
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      setEditing(false);
                      try {
                        await loadPrescriptionById(prescription.id);
                      } catch (err) {
                        setError(
                          err instanceof Error
                            ? err.message
                            : "Unable to reload prescription.",
                        );
                      }
                    }}
                    disabled={saving}
                    className="rounded-lg border px-5 py-2.5 disabled:opacity-50"
                  >
                    Cancel
                  </button>
                </>
              )}
            </div>
          )}

          {canVerify && prescription.status === "pending" && (
            <button
              type="button"
              onClick={verifyPrescription}
              disabled={saving}
              className="rounded-lg bg-blue-600 px-5 py-2.5 text-white disabled:opacity-50"
            >
              {saving ? "Verifying..." : "Verify Prescription"}
            </button>
          )}

          {canVerify &&
            ["verified", "partially_dispensed"].includes(
              prescription.status,
            ) && (
              <div className="space-y-3 border-t pt-5">
                <h3 className="font-semibold">Dispense Medicine</h3>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-sm font-medium">
                      Medicine
                    </label>
                    <select
                      value={dispenseIndex}
                      onChange={(e) => setDispenseIndex(Number(e.target.value))}
                      className="w-full rounded-lg border px-3 py-2"
                    >
                      {prescription.medicines.map((medicine, index) => {
                        const remaining =
                          medicine.quantity -
                          (medicine.dispensed_quantity ?? 0);

                        return (
                          <option
                            key={index}
                            value={index}
                            disabled={remaining <= 0}
                          >
                            {medicine.medicine_name} — Remaining: {remaining}
                          </option>
                        );
                      })}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-sm font-medium">
                      Quantity to dispense
                    </label>
                    <input
                      type="number"
                      min={1}
                      value={dispenseQuantity}
                      onChange={(e) => setDispenseQuantity(e.target.value)}
                      className="w-full rounded-lg border px-3 py-2"
                    />
                  </div>
                </div>

                <button
                  type="button"
                  onClick={dispenseMedicine}
                  disabled={saving}
                  className="rounded-lg bg-green-600 px-5 py-2.5 text-white disabled:opacity-50"
                >
                  {saving ? "Processing..." : "Dispense"}
                </button>
              </div>
            )}
        </section>
      )}
    </div>
  );
}
