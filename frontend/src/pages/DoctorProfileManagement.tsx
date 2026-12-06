import { useCallback, useEffect, useState } from "react";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";

type Department = {
  id: string;
  name: string;
  status: "active" | "inactive";
};

type DoctorProfile = {
  id: string;
  user_id: string;
  hospital_id: string;
  department_ids: string[];
  specialization: string;
  qualification: string[];
  license_number: string;
  experience_years: number;
  created_at: string;
  updated_at: string;
};

type ProfileForm = {
  specialization: string;
  qualification: string;
  license_number: string;
  experience_years: string;
};

const initialForm: ProfileForm = {
  specialization: "",
  qualification: "",
  license_number: "",
  experience_years: "",
};

function DoctorSignatureUpload() {
  const { request } = useApi();
  const [file, setFile] = useState<File | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const uploadSignature = async () => {
    if (!file) {
      setError("Select a PNG signature image first.");
      return;
    }

    if (file.type !== "image/png") {
      setError("Only PNG signature images are supported.");
      return;
    }

    if (file.size === 0 || file.size > 2 * 1024 * 1024) {
      setError("Choose a non-empty PNG file no larger than 2 MB.");
      return;
    }

    setSaving(true);
    setError("");
    setMessage("");

    try {
      const formData = new FormData();
      formData.append("file", file);

      const response = await request("/users/doctor/signature", {
        method: "POST",
        body: formData,
      });
      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(data.detail || "Unable to upload signature.");
      }

      setMessage(data.message || "Doctor signature uploaded successfully.");
      setFile(null);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to upload signature.",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="mx-auto max-w-3xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-gray-900">Digital Signature</h2>
        <p className="mt-1 text-sm text-gray-500">
          Upload your PNG signature for use on generated prescriptions.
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

      <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
        <label className="block space-y-2 text-sm font-medium text-gray-700">
          Signature image (PNG, maximum 2 MB)
          <input
            type="file"
            accept="image/png,.png"
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setError("");
              setMessage("");
            }}
            className="block w-full rounded-lg border border-gray-300 p-3 text-sm"
          />
        </label>

        {file && (
          <p className="mt-3 text-sm text-gray-600">
            Selected: {file.name} ({(file.size / 1024).toFixed(1)} KB)
          </p>
        )}

        <button
          type="button"
          onClick={uploadSignature}
          disabled={!file || saving}
          className="mt-5 rounded-lg bg-blue-600 px-6 py-3 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {saving ? "Uploading..." : "Upload Signature"}
        </button>
      </div>
    </section>
  );
}

export default function DoctorProfileManagement() {
  const { request } = useApi();
  const { user } = useAuth();

  const hospitalId = (user as { hospital_id?: string } | null)?.hospital_id;

  const [doctorId, setDoctorId] = useState("");
  const [departments, setDepartments] = useState<Department[]>([]);
  const [selectedDepartments, setSelectedDepartments] = useState<string[]>([]);
  const [profile, setProfile] = useState<DoctorProfile | null>(null);
  const [form, setForm] = useState<ProfileForm>(initialForm);

  const [loadingDepartments, setLoadingDepartments] = useState(true);
  const [loadingProfile, setLoadingProfile] = useState(false);
  const [saving, setSaving] = useState(false);

  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const loadDepartments = useCallback(async () => {
    if (!hospitalId) {
      setLoadingDepartments(false);
      return;
    }

    setLoadingDepartments(true);
    setError("");

    try {
      const response = await request(`/departments/${hospitalId}`);
      const data = await response.json().catch(() => []);

      if (!response.ok) {
        throw new Error(data.detail || "Unable to load departments.");
      }

      const departmentList = Array.isArray(data)
        ? data
        : (data.departments ?? []);

      setDepartments(
        departmentList.filter(
          (department: Department) => department.status === "active",
        ),
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load departments.",
      );
    } finally {
      setLoadingDepartments(false);
    }
  }, [hospitalId, request]);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (active) void loadDepartments();
    });
    return () => {
      active = false;
    };
  }, [loadDepartments]);

  const resetProfile = () => {
    setProfile(null);
    setForm(initialForm);
    setSelectedDepartments([]);
    setMessage("");
    setError("");
  };

  const loadProfile = async () => {
    const id = doctorId.trim();

    if (!id) {
      setError("Please enter the doctor's user ID.");
      return;
    }

    if (!hospitalId) {
      setError("Your account is not assigned to a hospital.");
      return;
    }

    setLoadingProfile(true);
    setError("");
    setMessage("");
    setProfile(null);

    try {
      const response = await request(`/doctor-profiles/${hospitalId}/${id}`);

      const data = await response.json().catch(() => ({}));

      if (response.status === 404) {
        setForm(initialForm);
        setSelectedDepartments([]);
        setMessage("No profile exists for this doctor. You can create one.");
        return;
      }

      if (!response.ok) {
        throw new Error(data.detail || "Unable to load doctor profile.");
      }

      const loadedProfile = data as DoctorProfile;

      setProfile(loadedProfile);
      setForm({
        specialization: loadedProfile.specialization,
        qualification: loadedProfile.qualification.join("\n"),
        license_number: loadedProfile.license_number,
        experience_years: String(loadedProfile.experience_years),
      });
      setSelectedDepartments(loadedProfile.department_ids);
      setMessage("Doctor profile loaded successfully.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load doctor profile.",
      );
    } finally {
      setLoadingProfile(false);
    }
  };

  const toggleDepartment = (departmentId: string) => {
    setSelectedDepartments((previous) =>
      previous.includes(departmentId)
        ? previous.filter((id) => id !== departmentId)
        : [...previous, departmentId],
    );
  };

  const saveProfile = async () => {
    if (!hospitalId) {
      setError("Your account is not assigned to a hospital.");
      return;
    }

    if (!doctorId.trim()) {
      setError("Please enter the doctor's user ID.");
      return;
    }

    const qualifications = form.qualification
      .split(/[\n,]+/)
      .map((item) => item.trim())
      .filter(Boolean);

    const experience = Number(form.experience_years);

    if (selectedDepartments.length === 0 && !profile) {
      setError("Select at least one department.");
      return;
    }

    if (qualifications.length === 0) {
      setError("Enter at least one qualification.");
      return;
    }

    if (!Number.isInteger(experience) || experience < 0 || experience > 80) {
      setError("Experience must be a whole number between 0 and 80.");
      return;
    }

    if (form.specialization.trim().length < 2) {
      setError("Specialization must contain at least 2 characters.");
      return;
    }

    if (form.license_number.trim().length < 3) {
      setError("License number must contain at least 3 characters.");
      return;
    }

    setSaving(true);
    setError("");
    setMessage("");

    const payload = {
      specialization: form.specialization.trim(),
      qualification: qualifications,
      license_number: form.license_number.trim().toUpperCase(),
      experience_years: experience,
    };

    try {
      const endpoint = `/doctor-profiles/${hospitalId}/${doctorId.trim()}`;

      const response = await request(endpoint, {
        method: profile ? "PATCH" : "POST",
        body: JSON.stringify(
          profile
            ? payload
            : {
                ...payload,
                department_ids: selectedDepartments,
              },
        ),
      });

      const data = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(
          data.detail ||
            (profile
              ? "Unable to update doctor profile."
              : "Unable to create doctor profile."),
        );
      }

      setProfile(data as DoctorProfile);
      setSelectedDepartments(data.department_ids ?? selectedDepartments);

      setMessage(
        profile
          ? "Doctor profile updated successfully."
          : "Doctor profile created successfully.",
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to save doctor profile.",
      );
    } finally {
      setSaving(false);
    }
  };

  const inputClass =
    "w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100";

  if ((user as { role?: string } | null)?.role === "doctor") {
    return <DoctorSignatureUpload />;
  }

  if (!hospitalId) {
    return (
      <div className="rounded-xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-800">
        Your account is not assigned to a hospital. Doctor profile management
        requires a hospital assignment.
      </div>
    );
  }

  return (
    <section className="mx-auto max-w-5xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-gray-900">
          Doctor Profile Management
        </h2>
        <p className="mt-1 text-sm text-gray-500">
          Create and manage doctors' professional profiles.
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

      <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
        <h3 className="text-lg font-semibold text-gray-900">Select Doctor</h3>

        <p className="mt-1 text-sm text-gray-500">
          Enter the user ID of an active doctor assigned to this hospital.
        </p>

        <div className="mt-4 flex flex-col gap-3 sm:flex-row">
          <input
            value={doctorId}
            onChange={(event) => {
              setDoctorId(event.target.value);
              resetProfile();
            }}
            placeholder="Enter doctor's user ObjectId"
            className={inputClass}
          />

          <button
            type="button"
            onClick={loadProfile}
            disabled={loadingProfile || !doctorId.trim()}
            className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {loadingProfile ? "Loading..." : "Load Profile"}
          </button>
        </div>
      </div>

      <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
        <div className="mb-5">
          <h3 className="text-lg font-semibold text-gray-900">
            Professional Information
          </h3>
          <p className="mt-1 text-sm text-gray-500">
            Enter the doctor's qualifications and professional details.
          </p>
        </div>

        <div className="grid gap-5 md:grid-cols-2">
          <label className="block space-y-1 text-sm font-medium text-gray-700">
            Specialization
            <input
              required
              minLength={2}
              maxLength={100}
              value={form.specialization}
              onChange={(event) =>
                setForm((previous) => ({
                  ...previous,
                  specialization: event.target.value,
                }))
              }
              placeholder="e.g. Cardiology"
              className={inputClass}
            />
          </label>

          <label className="block space-y-1 text-sm font-medium text-gray-700">
            Medical License Number
            <input
              required
              minLength={3}
              maxLength={100}
              value={form.license_number}
              onChange={(event) =>
                setForm((previous) => ({
                  ...previous,
                  license_number: event.target.value,
                }))
              }
              placeholder="e.g. MED123456"
              className={inputClass}
            />
          </label>

          <label className="block space-y-1 text-sm font-medium text-gray-700">
            Experience (years)
            <input
              required
              type="number"
              min={0}
              max={80}
              step={1}
              value={form.experience_years}
              onChange={(event) =>
                setForm((previous) => ({
                  ...previous,
                  experience_years: event.target.value,
                }))
              }
              placeholder="e.g. 8"
              className={inputClass}
            />
          </label>

          <label className="block space-y-1 text-sm font-medium text-gray-700 md:col-span-2">
            Qualifications
            <textarea
              required
              rows={4}
              value={form.qualification}
              onChange={(event) =>
                setForm((previous) => ({
                  ...previous,
                  qualification: event.target.value,
                }))
              }
              placeholder={"Enter one qualification per line\nMBBS\nMD"}
              className={inputClass}
            />
            <span className="text-xs font-normal text-gray-500">
              Enter each qualification on a new line or separate them with
              commas.
            </span>
          </label>
        </div>
      </div>

      <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
        <h3 className="text-lg font-semibold text-gray-900">
          Department Assignment
        </h3>

        <p className="mt-1 text-sm text-gray-500">
          Select the active departments where this doctor works.
        </p>

        {profile && (
          <p className="mt-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
            Department assignments cannot currently be changed through the
            backend update endpoint.
          </p>
        )}

        {loadingDepartments ? (
          <p className="mt-4 text-sm text-gray-500">Loading departments...</p>
        ) : departments.length === 0 ? (
          <p className="mt-4 text-sm text-gray-500">
            No active departments found. Create an active department first.
          </p>
        ) : (
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {departments.map((department) => (
              <label
                key={department.id}
                className={`flex items-center gap-3 rounded-lg border p-4 text-sm ${
                  selectedDepartments.includes(department.id)
                    ? "border-blue-300 bg-blue-50"
                    : "border-gray-200"
                } ${profile ? "cursor-not-allowed opacity-70" : "cursor-pointer"}`}
              >
                <input
                  type="checkbox"
                  checked={selectedDepartments.includes(department.id)}
                  disabled={Boolean(profile)}
                  onChange={() => toggleDepartment(department.id)}
                  className="h-4 w-4 accent-blue-600"
                />
                <span className="font-medium text-gray-800">
                  {department.name}
                </span>
              </label>
            ))}
          </div>
        )}
      </div>

      {profile && (
        <div className="rounded-xl border border-gray-200 bg-gray-50 p-5">
          <h3 className="font-semibold text-gray-900">Profile Information</h3>
          <div className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
            <p>
              <span className="text-gray-500">Profile ID:</span>{" "}
              <span className="break-all font-medium">{profile.id}</span>
            </p>
            <p>
              <span className="text-gray-500">Doctor ID:</span>{" "}
              <span className="break-all font-medium">{profile.user_id}</span>
            </p>
            <p>
              <span className="text-gray-500">Created:</span>{" "}
              <span className="font-medium">
                {new Date(profile.created_at).toLocaleString()}
              </span>
            </p>
            <p>
              <span className="text-gray-500">Last updated:</span>{" "}
              <span className="font-medium">
                {new Date(profile.updated_at).toLocaleString()}
              </span>
            </p>
          </div>
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={saveProfile}
          disabled={
            saving || loadingProfile || !doctorId.trim() || loadingDepartments
          }
          className="rounded-lg bg-blue-600 px-6 py-3 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {saving
            ? "Saving..."
            : profile
              ? "Update Doctor Profile"
              : "Create Doctor Profile"}
        </button>

        <button
          type="button"
          onClick={resetProfile}
          className="rounded-lg border border-gray-300 px-6 py-3 text-sm font-medium text-gray-700 hover:bg-gray-50"
        >
          Clear Form
        </button>
      </div>
    </section>
  );
}
