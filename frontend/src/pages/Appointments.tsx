import { useEffect, useState, type FormEvent } from "react";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import AppointmentList from "../components/AppointmentList";

type Doctor = {
  doctor_id: string;
  full_name: string;
  email: string;
  phone_number?: string;
};

type Department = {
  id?: string;
  _id?: string;
  name: string;
};

type ApiError = {
  detail?: string;
  message?: string;
};

async function readResponse(response: Response) {
  try {
    return await response.json();
  } catch {
    return {};
  }
}

function getInitialMinimumDateTime(): string {
  const date = new Date();
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
  return date.toISOString().slice(0, 16);
}

const INITIAL_MIN_DATETIME = getInitialMinimumDateTime();

export default function Appointments() {
  const { request } = useApi();
  const { user } = useAuth();

  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [doctorId, setDoctorId] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [scheduledAt, setScheduledAt] = useState("");
  const [duration, setDuration] = useState(30);
  const [reason, setReason] = useState("");
  const [loading, setLoading] = useState(user?.role === "patient");
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    async function loadOptions() {
      setError("");

      try {
        const [doctorResponse, departmentResponse] = await Promise.all([
          request("/appointments/doctors"),
          request("/appointments/departments"),
        ]);

        const doctorData = await readResponse(doctorResponse);
        const departmentData = await readResponse(departmentResponse);

        if (!doctorResponse.ok) {
          throw new Error(doctorData.detail || "Unable to load doctors.");
        }

        if (!departmentResponse.ok) {
          throw new Error(
            departmentData.detail || "Unable to load departments.",
          );
        }

        const doctorList = Array.isArray(doctorData)
          ? doctorData
          : doctorData.doctors || [];

        const departmentList = Array.isArray(departmentData)
          ? departmentData
          : departmentData.departments || [];

        if (active) {
          setDoctors(doctorList);
          setDepartments(departmentList);
        }
      } catch (err) {
        if (active) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to load appointment options.",
          );
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    if (user?.role === "patient") {
      void loadOptions();
    }

    return () => {
      active = false;
    };
  }, [request, user?.role]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    setSubmitting(true);
    setError("");
    setMessage("");

    try {
      if (!doctorId || !departmentId) {
        throw new Error("Please select a doctor and department.");
      }

      if (!scheduledAt) {
        throw new Error("Please select an appointment date and time.");
      }

      const selectedDate = new Date(scheduledAt);

      if (
        Number.isNaN(selectedDate.getTime()) ||
        selectedDate.getTime() <= Date.now()
      ) {
        throw new Error("Choose a valid future appointment date and time.");
      }

      const response = await request("/appointments/book", {
        method: "POST",
        body: JSON.stringify({
          doctor_id: doctorId,
          department_id: departmentId,
          scheduled_at: selectedDate.toISOString(),
          duration_minutes: duration,
          reason: reason.trim(),
        }),
      });

      const data: ApiError = await readResponse(response);

      if (!response.ok) {
        if (response.status === 409) {
          throw new Error(
            data.detail ||
              "This appointment slot is no longer available. Please select another time.",
          );
        }

        throw new Error(
          data.detail || data.message || "Appointment booking failed.",
        );
      }

      setMessage("Appointment booked successfully.");
      window.dispatchEvent(new Event("notifications-updated"));

      setDoctorId("");
      setDepartmentId("");
      setScheduledAt("");
      setDuration(30);
      setReason("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setSubmitting(false);
    }
  };

  if (user?.role !== "patient") {
    return (
      <div className="rounded-xl border bg-white p-6 text-gray-600">
        Appointment booking is currently available through the patient portal.
      </div>
    );
  }

  const hasDoctors = doctors.length > 0;
  const hasDepartments = departments.length > 0;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">
          Book an Appointment
        </h1>
        <p className="mt-1 text-sm text-gray-500">
          Select a doctor and schedule your appointment.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="space-y-5 rounded-xl border bg-white p-6 shadow-sm"
      >
        {loading && (
          <p className="text-sm text-gray-500">
            Loading doctors and departments...
          </p>
        )}

        {error && (
          <p
            role="alert"
            className="rounded-lg bg-red-50 p-3 text-sm text-red-700"
          >
            {error}
          </p>
        )}

        <div>
          <label className="mb-2 block text-sm font-medium text-gray-700">
            Doctor
          </label>
          <select
            required
            value={doctorId}
            onChange={(event) => setDoctorId(event.target.value)}
            className="w-full rounded-lg border border-gray-300 p-3"
            disabled={loading || !hasDoctors}
          >
            <option value="">Select a doctor</option>
            {doctors.map((doctor) => (
              <option key={doctor.doctor_id} value={doctor.doctor_id}>
                {doctor.full_name}
              </option>
            ))}
          </select>

          {!loading && !hasDoctors && (
            <p className="mt-1 text-sm text-gray-500">
              No doctors are currently available.
            </p>
          )}
        </div>

        <div>
          <label className="mb-2 block text-sm font-medium text-gray-700">
            Department
          </label>
          <select
            required
            value={departmentId}
            onChange={(event) => setDepartmentId(event.target.value)}
            className="w-full rounded-lg border border-gray-300 p-3"
            disabled={loading || !hasDepartments}
          >
            <option value="">Select a department</option>
            {departments.map((department) => {
              const id = department.id || department._id || "";

              return (
                <option key={id} value={id}>
                  {department.name}
                </option>
              );
            })}
          </select>

          {!loading && !hasDepartments && (
            <p className="mt-1 text-sm text-gray-500">
              No departments are currently available.
            </p>
          )}
        </div>

        <div>
          <label className="mb-2 block text-sm font-medium text-gray-700">
            Appointment Date and Time
          </label>
          <input
            type="datetime-local"
            required
            min={INITIAL_MIN_DATETIME}
            value={scheduledAt}
            onChange={(event) => setScheduledAt(event.target.value)}
            className="w-full rounded-lg border border-gray-300 p-3"
          />
        </div>

        <div>
          <label className="mb-2 block text-sm font-medium text-gray-700">
            Duration
          </label>
          <select
            value={duration}
            onChange={(event) => setDuration(Number(event.target.value))}
            className="w-full rounded-lg border border-gray-300 p-3"
          >
            <option value={30}>30 minutes</option>
            <option value={45}>45 minutes</option>
            <option value={60}>60 minutes</option>
            <option value={90}>90 minutes</option>
            <option value={120}>120 minutes</option>
          </select>
        </div>

        <div>
          <label className="mb-2 block text-sm font-medium text-gray-700">
            Reason for Appointment
          </label>
          <textarea
            required
            minLength={3}
            maxLength={500}
            rows={4}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            placeholder="Describe the reason for your visit"
            className="w-full rounded-lg border border-gray-300 p-3"
          />
        </div>

        {message && (
          <p
            role="status"
            className="rounded-lg bg-green-50 p-3 text-sm text-green-700"
          >
            {message}
          </p>
        )}

        <button
          type="submit"
          disabled={submitting || loading || !hasDoctors || !hasDepartments}
          className="w-full rounded-lg bg-blue-600 px-5 py-3 font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {submitting ? "Booking..." : "Book Appointment"}
        </button>
      </form>

      <AppointmentList />
    </div>
  );
}
