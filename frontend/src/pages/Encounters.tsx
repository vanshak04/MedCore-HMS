import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../services/api";
import { useAuth } from "../context/AuthContext";
import { useSearchParams } from "react-router";

type DiagnosisDetail = {
  name: string;
  icd10_code: string;
  diagnosis_type: "suspected" | "confirmed";
};

type AllergyEntry = {
  allergen: string;
  reaction: string;
  severity: "mild" | "moderate" | "severe" | "unknown";
};

type VaccinationEntry = {
  vaccine_name: string;
  administered_on: string;
  notes: string;
};

type FamilyHistoryEntry = {
  condition: string;
  relationship: string;
  notes: string;
};

type Encounter = {
  id: string;
  patient_id: string;
  appointment_id: string | null;
  encounter_type: "OPD" | "IPD" | "emergency";
  chief_complaint: string;
  symptoms: string[];
  clinical_notes: string | null;
  diagnosis: string[];
  diagnosis_details: DiagnosisDetail[];
  treatment_plan: string | null;
  allergies: AllergyEntry[];
  vaccination_history: VaccinationEntry[];
  family_history: FamilyHistoryEntry[];
  status: "open" | "completed" | "cancelled";
  version?: number;
  created_at: string;
};

const emptyDiagnosis = (): DiagnosisDetail => ({
  name: "",
  icd10_code: "",
  diagnosis_type: "confirmed",
});

const emptyAllergy = (): AllergyEntry => ({
  allergen: "",
  reaction: "",
  severity: "unknown",
});

const emptyVaccination = (): VaccinationEntry => ({
  vaccine_name: "",
  administered_on: "",
  notes: "",
});

const emptyFamilyHistory = (): FamilyHistoryEntry => ({
  condition: "",
  relationship: "",
  notes: "",
});

function Encounters() {
  const { accessToken, refreshAccessToken, user } = useAuth();
  const isDoctor = user?.role === "doctor";
  const [searchParams] = useSearchParams();
  const [encounters, setEncounters] = useState<Encounter[]>([]);
  const [selectedEncounter, setSelectedEncounter] = useState<Encounter | null>(
    null,
  );

  const [patientId, setPatientId] = useState("");
  const [appointmentId, setAppointmentId] = useState("");
  const [encounterType, setEncounterType] = useState<
    "OPD" | "IPD" | "emergency"
  >("OPD");
  const [chiefComplaint, setChiefComplaint] = useState("");
  const [symptoms, setSymptoms] = useState("");

  const [clinicalNotes, setClinicalNotes] = useState("");
  const [diagnosis, setDiagnosis] = useState("");
  const [diagnosisDetails, setDiagnosisDetails] = useState<DiagnosisDetail[]>([
    emptyDiagnosis(),
  ]);
  const [treatmentPlan, setTreatmentPlan] = useState("");
  const [allergies, setAllergies] = useState<AllergyEntry[]>([]);
  const [vaccinations, setVaccinations] = useState<VaccinationEntry[]>([]);
  const [familyHistory, setFamilyHistory] = useState<FamilyHistoryEntry[]>([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const request = useCallback(async (endpoint: string, options: RequestInit = {}) => {
    const response = await apiRequest(endpoint, {
      ...options,
      accessToken,
      refreshAccessToken,
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      throw new Error(
        typeof data.detail === "string" ? data.detail : "Request failed.",
      );
    }

    return data;
  }, [accessToken, refreshAccessToken]);

  const loadEncounters = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const data = await request("/encounters/?page=1&limit=100");
      setEncounters(Array.isArray(data.items) ? data.items : []);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load encounters.",
      );
    } finally {
      setLoading(false);
    }
  }, [request]);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (active) void loadEncounters();
    });
    return () => {
      active = false;
    };
  }, [loadEncounters]);

  const openEncounter = useCallback(async (id: string) => {
    setError("");
    setMessage("");

    try {
      const data: Encounter = await request(`/encounters/${id}`);

      setSelectedEncounter(data);
      setClinicalNotes(data.clinical_notes ?? "");
      setDiagnosis((data.diagnosis ?? []).join("\n"));
      setDiagnosisDetails(
        Array.isArray(data.diagnosis_details) && data.diagnosis_details.length
          ? data.diagnosis_details.map((item: DiagnosisDetail) => ({
              name: item.name ?? "",
              icd10_code: item.icd10_code ?? "",
              diagnosis_type: item.diagnosis_type ?? "confirmed",
            }))
          : [emptyDiagnosis()],
      );
      setTreatmentPlan(data.treatment_plan ?? "");
      setAllergies(Array.isArray(data.allergies) ? data.allergies : []);
      setVaccinations(
        (Array.isArray(data.vaccination_history)
          ? data.vaccination_history
          : []
        ).map((item: VaccinationEntry) => ({
          ...item,
          administered_on: item.administered_on
            ? item.administered_on.slice(0, 10)
            : "",
        })),
      );
      setFamilyHistory(
        Array.isArray(data.family_history) ? data.family_history : [],
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to open encounter.",
      );
    }
  }, [request]);

  useEffect(() => {
    const encounterId = searchParams.get("encounterId");
    if (!encounterId) return;
    let active = true;
    queueMicrotask(() => {
      if (active) void openEncounter(encounterId);
    });
    return () => {
      active = false;
    };
  }, [searchParams, openEncounter]);

  const createEncounter = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    setMessage("");

    if (!patientId.trim()) {
      setError("Patient ID is required.");
      return;
    }

    setSaving(true);

    try {
      const data: Encounter = await request("/encounters/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          patient_id: patientId.trim(),
          appointment_id: appointmentId.trim() || null,
          encounter_type: encounterType,
          chief_complaint: chiefComplaint.trim(),
          symptoms: symptoms
            .split(",")
            .map((item) => item.trim())
            .filter(Boolean),
        }),
      });

      setMessage("Encounter created successfully.");
      setPatientId("");
      setAppointmentId("");
      setChiefComplaint("");
      setSymptoms("");
      setSelectedEncounter(data);
      await loadEncounters();
      await openEncounter(data.id);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to create encounter.",
      );
    } finally {
      setSaving(false);
    }
  };

  const saveEncounter = async () => {
    if (!selectedEncounter) return;

    setError("");
    setMessage("");
    setSaving(true);

    try {
      const payload = {
        clinical_notes: clinicalNotes,
        diagnosis: diagnosis
          .split("\n")
          .map((item) => item.trim())
          .filter(Boolean),
        diagnosis_details: diagnosisDetails
          .filter((item) => item.name.trim())
          .map((item) => ({
            ...item,
            name: item.name.trim(),
            icd10_code: item.icd10_code.trim() || null,
          })),
        treatment_plan: treatmentPlan,
        allergies: allergies.filter(
          (item) => item.allergen.trim() && item.reaction.trim(),
        ),
        vaccination_history: vaccinations
          .filter((item) => item.vaccine_name.trim())
          .map((item) => ({
            ...item,
            administered_on: item.administered_on || null,
            notes: item.notes.trim() || null,
          })),
        family_history: familyHistory.filter(
          (item) => item.condition.trim() && item.relationship.trim(),
        ),
      };

      const data: Encounter = await request(
        `/encounters/${selectedEncounter.id}`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        },
      );

      setSelectedEncounter(data);
      setMessage("Encounter updated successfully.");
      await loadEncounters();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to update encounter.",
      );
    } finally {
      setSaving(false);
    }
  };

  const completeEncounter = async () => {
    if (!selectedEncounter) return;

    if (!window.confirm("Are you sure you want to complete this encounter?")) {
      return;
    }

    setError("");
    setMessage("");
    setSaving(true);

    try {
      const data: Encounter = await request(
        `/encounters/${selectedEncounter.id}/complete`,
        { method: "PATCH" },
      );

      setSelectedEncounter(data);
      setMessage("Encounter completed successfully.");
      await loadEncounters();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to complete encounter.",
      );
    } finally {
      setSaving(false);
    }
  };

  const updateDiagnosisDetail = (
    index: number,
    field: keyof DiagnosisDetail,
    value: string,
  ) => {
    setDiagnosisDetails((previous) =>
      previous.map((item, itemIndex) =>
        itemIndex === index ? { ...item, [field]: value } : item,
      ),
    );
  };

  const updateAllergy = (
    index: number,
    field: keyof AllergyEntry,
    value: string,
  ) => {
    setAllergies((previous) =>
      previous.map((item, itemIndex) =>
        itemIndex === index ? { ...item, [field]: value } : item,
      ),
    );
  };

  const updateVaccination = (
    index: number,
    field: keyof VaccinationEntry,
    value: string,
  ) => {
    setVaccinations((previous) =>
      previous.map((item, itemIndex) =>
        itemIndex === index ? { ...item, [field]: value } : item,
      ),
    );
  };

  const updateFamilyHistory = (
    index: number,
    field: keyof FamilyHistoryEntry,
    value: string,
  ) => {
    setFamilyHistory((previous) =>
      previous.map((item, itemIndex) =>
        itemIndex === index ? { ...item, [field]: value } : item,
      ),
    );
  };

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Medical Encounters</h1>
        <p className="mt-1 text-sm text-gray-500">
          Create and manage patient clinical encounters.
        </p>
      </div>

      {error && (
        <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>
      )}

      {message && (
        <p className="rounded-lg bg-green-50 p-3 text-sm text-green-700">
          {message}
        </p>
      )}

      {isDoctor && (
        <section className="rounded-xl border bg-white p-6 shadow-sm">
          <h2 className="mb-5 text-lg font-semibold">Create Encounter</h2>

          <form onSubmit={createEncounter} className="space-y-4">
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label className="mb-1 block text-sm font-medium">
                  Patient ID
                </label>
                <input
                  required
                  value={patientId}
                  onChange={(event) => setPatientId(event.target.value)}
                  className="w-full rounded-lg border px-3 py-2"
                  placeholder="Patient MongoDB ID"
                />
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">
                  Appointment ID
                </label>
                <input
                  value={appointmentId}
                  onChange={(event) => setAppointmentId(event.target.value)}
                  className="w-full rounded-lg border px-3 py-2"
                  placeholder="Optional appointment ID"
                />
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">
                  Encounter Type
                </label>
                <select
                  value={encounterType}
                  onChange={(event) =>
                    setEncounterType(
                      event.target.value as "OPD" | "IPD" | "emergency",
                    )
                  }
                  className="w-full rounded-lg border px-3 py-2"
                >
                  <option value="OPD">OPD</option>
                  <option value="IPD">IPD</option>
                  <option value="emergency">Emergency</option>
                </select>
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium">
                  Chief Complaint
                </label>
                <input
                  required
                  minLength={3}
                  maxLength={500}
                  value={chiefComplaint}
                  onChange={(event) => setChiefComplaint(event.target.value)}
                  className="w-full rounded-lg border px-3 py-2"
                  placeholder="Reason for consultation"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-sm font-medium">Symptoms</label>
              <input
                value={symptoms}
                onChange={(event) => setSymptoms(event.target.value)}
                className="w-full rounded-lg border px-3 py-2"
                placeholder="Fever, headache, fatigue"
              />
              <p className="mt-1 text-xs text-gray-500">
                Separate symptoms with commas.
              </p>
            </div>

            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-blue-600 px-5 py-3 font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {saving ? "Creating..." : "Create Encounter"}
            </button>
          </form>
        </section>
      )}

      <section className="rounded-xl border bg-white p-6 shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">Existing Encounters</h2>
          {!isDoctor && (
            <span className="text-xs text-gray-500">Read-only access</span>
          )}
        </div>

        {loading ? (
          <p className="text-sm text-gray-500">Loading encounters...</p>
        ) : encounters.length === 0 ? (
          <p className="text-sm text-gray-500">No encounters found.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b text-gray-500">
                  <th className="p-3">Patient ID</th>
                  <th className="p-3">Type</th>
                  <th className="p-3">Complaint</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Action</th>
                </tr>
              </thead>
              <tbody>
                {encounters.map((item) => (
                  <tr key={item.id} className="border-b">
                    <td className="p-3">{item.patient_id}</td>
                    <td className="p-3">{item.encounter_type}</td>
                    <td className="p-3">{item.chief_complaint}</td>
                    <td className="p-3 capitalize">{item.status}</td>
                    <td className="p-3">
                      <button
                        type="button"
                        onClick={() => openEncounter(item.id)}
                        className="font-medium text-blue-600 hover:underline"
                      >
                        Open
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {selectedEncounter && (
        <section className="space-y-6 rounded-xl border bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold">Clinical Record</h2>
              <p className="text-sm text-gray-500">
                Patient ID: {selectedEncounter.patient_id}
              </p>
            </div>
            <span className="rounded-full bg-gray-100 px-3 py-1 text-sm capitalize">
              {selectedEncounter.status}
            </span>
          </div>

          <div>
            <label className="mb-1 block text-sm font-medium">
              Clinical Notes
            </label>
            <textarea
              rows={4}
              maxLength={10000}
              disabled={!isDoctor || selectedEncounter.status !== "open"}
              value={clinicalNotes}
              onChange={(event) => setClinicalNotes(event.target.value)}
              className="w-full rounded-lg border px-3 py-2 disabled:bg-gray-100"
            />
          </div>

          <div>
            <label className="mb-1 block text-sm font-medium">Diagnosis</label>
            <textarea
              rows={3}
              disabled={!isDoctor || selectedEncounter.status !== "open"}
              value={diagnosis}
              onChange={(event) => setDiagnosis(event.target.value)}
              className="w-full rounded-lg border px-3 py-2 disabled:bg-gray-100"
              placeholder="One diagnosis per line"
            />
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold">Diagnosis Details</h3>
              <button
                type="button"
                disabled={!isDoctor || selectedEncounter.status !== "open"}
                onClick={() =>
                  setDiagnosisDetails((previous) => [
                    ...previous,
                    emptyDiagnosis(),
                  ])
                }
                className="text-sm font-medium text-blue-600 disabled:opacity-50"
              >
                Add diagnosis
              </button>
            </div>

            {diagnosisDetails.map((item, index) => (
              <div key={index} className="grid gap-3 md:grid-cols-3">
                <input
                  value={item.name}
                  disabled={!isDoctor || selectedEncounter.status !== "open"}
                  onChange={(event) =>
                    updateDiagnosisDetail(index, "name", event.target.value)
                  }
                  placeholder="Diagnosis name"
                  className="rounded-lg border px-3 py-2"
                />
                <input
                  value={item.icd10_code}
                  disabled={!isDoctor || selectedEncounter.status !== "open"}
                  onChange={(event) =>
                    updateDiagnosisDetail(
                      index,
                      "icd10_code",
                      event.target.value,
                    )
                  }
                  placeholder="ICD-10 code"
                  className="rounded-lg border px-3 py-2"
                />
                <div className="flex gap-2">
                  <select
                    value={item.diagnosis_type}
                    disabled={!isDoctor || selectedEncounter.status !== "open"}
                    onChange={(event) =>
                      updateDiagnosisDetail(
                        index,
                        "diagnosis_type",
                        event.target.value,
                      )
                    }
                    className="min-w-0 flex-1 rounded-lg border px-3 py-2"
                  >
                    <option value="suspected">Suspected</option>
                    <option value="confirmed">Confirmed</option>
                  </select>
                  <button
                    type="button"
                    disabled={!isDoctor || selectedEncounter.status !== "open"}
                    onClick={() =>
                      setDiagnosisDetails((previous) =>
                        previous.filter((_, i) => i !== index),
                      )
                    }
                    className="text-sm text-red-600 disabled:opacity-50"
                  >
                    Remove
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div>
            <label className="mb-1 block text-sm font-medium">
              Treatment Plan
            </label>
            <textarea
              rows={4}
              maxLength={10000}
              disabled={!isDoctor || selectedEncounter.status !== "open"}
              value={treatmentPlan}
              onChange={(event) => setTreatmentPlan(event.target.value)}
              className="w-full rounded-lg border px-3 py-2 disabled:bg-gray-100"
            />
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold">Allergies</h3>
              <button
                type="button"
                disabled={!isDoctor || selectedEncounter.status !== "open"}
                onClick={() =>
                  setAllergies((previous) => [...previous, emptyAllergy()])
                }
                className="text-sm font-medium text-blue-600 disabled:opacity-50"
              >
                Add allergy
              </button>
            </div>

            {allergies.map((item, index) => (
              <div key={index} className="grid gap-3 md:grid-cols-3">
                <input
                  value={item.allergen}
                  disabled={!isDoctor || selectedEncounter.status !== "open"}
                  onChange={(event) =>
                    updateAllergy(index, "allergen", event.target.value)
                  }
                  placeholder="Allergen"
                  className="rounded-lg border px-3 py-2"
                />
                <input
                  value={item.reaction}
                  disabled={!isDoctor || selectedEncounter.status !== "open"}
                  onChange={(event) =>
                    updateAllergy(index, "reaction", event.target.value)
                  }
                  placeholder="Reaction"
                  className="rounded-lg border px-3 py-2"
                />
                <div className="flex gap-2">
                  <select
                    value={item.severity}
                    disabled={!isDoctor || selectedEncounter.status !== "open"}
                    onChange={(event) =>
                      updateAllergy(index, "severity", event.target.value)
                    }
                    className="min-w-0 flex-1 rounded-lg border px-3 py-2"
                  >
                    <option value="unknown">Unknown</option>
                    <option value="mild">Mild</option>
                    <option value="moderate">Moderate</option>
                    <option value="severe">Severe</option>
                  </select>
                  <button
                    type="button"
                    disabled={!isDoctor || selectedEncounter.status !== "open"}
                    onClick={() =>
                      setAllergies((previous) =>
                        previous.filter((_, i) => i !== index),
                      )
                    }
                    className="text-sm text-red-600 disabled:opacity-50"
                  >
                    Remove
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold">Vaccination History</h3>
              <button
                type="button"
                disabled={!isDoctor || selectedEncounter.status !== "open"}
                onClick={() =>
                  setVaccinations((previous) => [
                    ...previous,
                    emptyVaccination(),
                  ])
                }
                className="text-sm font-medium text-blue-600 disabled:opacity-50"
              >
                Add vaccination
              </button>
            </div>

            {vaccinations.map((item, index) => (
              <div key={index} className="grid gap-3 md:grid-cols-3">
                <input
                  value={item.vaccine_name}
                  disabled={!isDoctor || selectedEncounter.status !== "open"}
                  onChange={(event) =>
                    updateVaccination(index, "vaccine_name", event.target.value)
                  }
                  placeholder="Vaccine name"
                  className="rounded-lg border px-3 py-2"
                />
                <input
                  type="date"
                  value={item.administered_on}
                  disabled={!isDoctor || selectedEncounter.status !== "open"}
                  onChange={(event) =>
                    updateVaccination(
                      index,
                      "administered_on",
                      event.target.value,
                    )
                  }
                  className="rounded-lg border px-3 py-2"
                />
                <div className="flex gap-2">
                  <input
                    value={item.notes}
                    disabled={!isDoctor || selectedEncounter.status !== "open"}
                    onChange={(event) =>
                      updateVaccination(index, "notes", event.target.value)
                    }
                    placeholder="Notes"
                    className="min-w-0 flex-1 rounded-lg border px-3 py-2"
                  />
                  <button
                    type="button"
                    disabled={!isDoctor || selectedEncounter.status !== "open"}
                    onClick={() =>
                      setVaccinations((previous) =>
                        previous.filter((_, i) => i !== index),
                      )
                    }
                    className="text-sm text-red-600 disabled:opacity-50"
                  >
                    Remove
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold">Family History</h3>
              <button
                type="button"
                disabled={!isDoctor || selectedEncounter.status !== "open"}
                onClick={() =>
                  setFamilyHistory((previous) => [
                    ...previous,
                    emptyFamilyHistory(),
                  ])
                }
                className="text-sm font-medium text-blue-600 disabled:opacity-50"
              >
                Add family history
              </button>
            </div>

            {familyHistory.map((item, index) => (
              <div key={index} className="grid gap-3 md:grid-cols-3">
                <input
                  value={item.condition}
                  disabled={!isDoctor || selectedEncounter.status !== "open"}
                  onChange={(event) =>
                    updateFamilyHistory(index, "condition", event.target.value)
                  }
                  placeholder="Condition"
                  className="rounded-lg border px-3 py-2"
                />
                <input
                  value={item.relationship}
                  disabled={!isDoctor || selectedEncounter.status !== "open"}
                  onChange={(event) =>
                    updateFamilyHistory(
                      index,
                      "relationship",
                      event.target.value,
                    )
                  }
                  placeholder="Relationship"
                  className="rounded-lg border px-3 py-2"
                />
                <div className="flex gap-2">
                  <input
                    value={item.notes}
                    disabled={!isDoctor || selectedEncounter.status !== "open"}
                    onChange={(event) =>
                      updateFamilyHistory(index, "notes", event.target.value)
                    }
                    placeholder="Notes"
                    className="min-w-0 flex-1 rounded-lg border px-3 py-2"
                  />
                  <button
                    type="button"
                    disabled={!isDoctor || selectedEncounter.status !== "open"}
                    onClick={() =>
                      setFamilyHistory((previous) =>
                        previous.filter((_, i) => i !== index),
                      )
                    }
                    className="text-sm text-red-600 disabled:opacity-50"
                  >
                    Remove
                  </button>
                </div>
              </div>
            ))}
          </div>

          {isDoctor && selectedEncounter.status === "open" && (
            <div className="flex flex-wrap gap-3 border-t pt-5">
              <button
                type="button"
                onClick={saveEncounter}
                disabled={saving}
                className="rounded-lg bg-blue-600 px-5 py-3 font-medium text-white hover:bg-blue-700 disabled:opacity-50"
              >
                {saving ? "Saving..." : "Save Clinical Record"}
              </button>

              <button
                type="button"
                onClick={completeEncounter}
                disabled={saving}
                className="rounded-lg bg-green-600 px-5 py-3 font-medium text-white hover:bg-green-700 disabled:opacity-50"
              >
                Complete Encounter
              </button>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

export default Encounters;
