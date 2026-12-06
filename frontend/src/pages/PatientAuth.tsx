import {
  useEffect,
  useState,
  type SyntheticEvent,
  type ChangeEvent,
  type ReactNode,
} from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { useAuth } from "../context/AuthContext";

const API_URL = (import.meta.env.VITE_API_URL || "/api").replace(/\/+$/, "");

type Hospital = {
  id: string;
  name: string;
  address: string;
};

async function getErrorMessage(response: Response): Promise<string> {
  try {
    const data: unknown = await response.json();

    if (
      typeof data === "object" &&
      data !== null &&
      "detail" in data &&
      typeof data.detail === "string"
    ) {
      return data.detail;
    }
  } catch {
    return "Something went wrong. Please try again.";
  }

  return "Something went wrong. Please try again.";
}

function PatientAuthLayout({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  return (
    <main
      className="flex min-h-screen items-center justify-center bg-cover bg-center px-4 py-10"
      style={{ backgroundImage: "url('/medcore-hospital-bg.png')" }}
    >
      <div className="fixed inset-0 bg-slate-950/45" />
      <section className="relative z-10 w-full max-w-xl rounded-2xl bg-white p-7 shadow-2xl sm:p-9">
        <Link to="/" className="text-sm font-semibold text-blue-700">
          ← MedCore HMS
        </Link>
        <div className="mb-7 mt-5">
          <p className="text-sm font-semibold uppercase tracking-wider text-blue-700">
            Patient Portal
          </p>
          <h1 className="mt-2 text-3xl font-bold text-slate-900">{title}</h1>
          <p className="mt-2 text-sm text-slate-600">{subtitle}</p>
        </div>
        {children}
      </section>
    </main>
  );
}

export function PatientLogin() {
  const { user, accessToken, setAuth, isInitializing } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  if (isInitializing) {
    return <div className="p-10 text-center">Restoring your session...</div>;
  }

  if (user && accessToken) {
    return (
      <Navigate
        to={user.role === "patient" ? "/patient-portal" : "/dashboard"}
        replace
      />
    );
  }

  async function handleSubmit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);

    try {
      const loginResponse = await fetch(`${API_URL}/auth/patient/login`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });

      if (!loginResponse.ok) {
        throw new Error(await getErrorMessage(loginResponse));
      }

      const loginData: unknown = await loginResponse.json();

      if (
        typeof loginData !== "object" ||
        loginData === null ||
        !("access_token" in loginData) ||
        typeof loginData.access_token !== "string"
      ) {
        throw new Error("The server returned an invalid login response.");
      }

      const token = loginData.access_token;

      const userResponse = await fetch(`${API_URL}/auth/me`, {
        method: "GET",
        credentials: "include",
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!userResponse.ok) {
        throw new Error(await getErrorMessage(userResponse));
      }

      const userData = await userResponse.json();

      if (userData.role !== "patient") {
        throw new Error("This account is not a patient account.");
      }

      setAuth(token, {
        id: String(userData.id ?? userData._id),
        full_name: userData.full_name,
        email: userData.email,
        role: userData.role,
        hospital_id: userData.hospital_id ?? null,
      });

      navigate("/patient-portal", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to sign in.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <PatientAuthLayout
      title="Welcome back"
      subtitle="Sign in to access your appointments and health information."
    >
      <form onSubmit={handleSubmit} className="space-y-5">
        <div>
          <label
            htmlFor="patient-email"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Email address
          </label>
          <input
            id="patient-email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className="w-full rounded-lg border border-slate-300 px-4 py-3 outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-100"
          />
        </div>

        <div>
          <label
            htmlFor="patient-password"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Password
          </label>
          <input
            id="patient-password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className="w-full rounded-lg border border-slate-300 px-4 py-3 outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-100"
          />
        </div>

        {error && (
          <p
            role="alert"
            className="rounded-lg bg-red-50 p-3 text-sm text-red-700"
          >
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={loading}
          className="w-full rounded-lg bg-blue-700 px-4 py-3 font-semibold text-white transition hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {loading ? "Signing in..." : "Sign in"}
        </button>
      </form>

      <p className="mt-6 text-center text-sm text-slate-600">
        Don't have a patient account?{" "}
        <Link
          to="/patient/register"
          className="font-semibold text-blue-700 hover:underline"
        >
          Create account
        </Link>
      </p>
      <p className="mt-3 text-center text-sm text-slate-600">
        Are you a staff member?{" "}
        <Link
          to="/login"
          className="font-semibold text-blue-700 hover:underline"
        >
          Staff login
        </Link>
      </p>
    </PatientAuthLayout>
  );
}

export function PatientRegister() {
  const { user, accessToken, isInitializing } = useAuth();
  const navigate = useNavigate();

  const [hospitals, setHospitals] = useState<Hospital[]>([]);
  const [loadingHospitals, setLoadingHospitals] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [form, setForm] = useState({
    full_name: "",
    email: "",
    phone_number: "",
    password: "",
    date_of_birth: "",
    gender: "male",
    blood_group: "",
    address: "",
    hospital_id: "",
    emergency_name: "",
    emergency_relationship: "",
    emergency_phone: "",
  });

  useEffect(() => {
    let active = true;

    async function loadHospitals() {
      try {
        const response = await fetch(
          `${API_URL}/hospitals/public/registration-options`,
          { credentials: "include" },
        );

        if (!response.ok) {
          throw new Error(await getErrorMessage(response));
        }

        const data = await response.json();

        if (active) {
          setHospitals(Array.isArray(data.hospitals) ? data.hospitals : []);
        }
      } catch (err) {
        if (active) {
          setError(
            err instanceof Error ? err.message : "Unable to load hospitals.",
          );
        }
      } finally {
        if (active) setLoadingHospitals(false);
      }
    }

    void loadHospitals();

    return () => {
      active = false;
    };
  }, []);

  if (isInitializing) {
    return <div className="p-10 text-center">Restoring your session...</div>;
  }

  if (user && accessToken) {
    return (
      <Navigate
        to={user.role === "patient" ? "/patient-portal" : "/dashboard"}
        replace
      />
    );
  }

  function updateField(
    event: ChangeEvent<
      HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement
    >,
  ) {
    setForm((previous) => ({
      ...previous,
      [event.target.name]: event.target.value,
    }));
  }

  async function handleSubmit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSuccess("");
    setSubmitting(true);

    try {
      const payload = {
        full_name: form.full_name,
        email: form.email,
        phone_number: form.phone_number,
        password: form.password,
        date_of_birth: form.date_of_birth,
        gender: form.gender,
        blood_group: form.blood_group || null,
        address: form.address,
        hospital_id: form.hospital_id,
        emergency_contact: {
          name: form.emergency_name,
          relationship: form.emergency_relationship,
          phone_number: form.emergency_phone,
        },
      };

      const response = await fetch(`${API_URL}/auth/patient/register`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        throw new Error(await getErrorMessage(response));
      }

      const data = await response.json();

      setSuccess(
        data.message ||
          "Registration successful. Please verify your email before signing in.",
      );

      if (data.email_sent) {
        navigate("/patient/login", {
          replace: true,
          state: { registeredEmail: form.email },
        });
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to create your account.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <PatientAuthLayout
      title="Create your patient account"
      subtitle="Register to access your hospital's patient portal."
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label
            htmlFor="full_name"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Full name
          </label>
          <input
            id="full_name"
            name="full_name"
            required
            minLength={2}
            maxLength={100}
            value={form.full_name}
            onChange={updateField}
            className="w-full rounded-lg border border-slate-300 px-4 py-3"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label
              htmlFor="email"
              className="mb-1 block text-sm font-medium text-slate-700"
            >
              Email address
            </label>
            <input
              id="email"
              name="email"
              type="email"
              required
              autoComplete="email"
              value={form.email}
              onChange={updateField}
              className="w-full rounded-lg border border-slate-300 px-4 py-3"
            />
          </div>
          <div>
            <label
              htmlFor="phone_number"
              className="mb-1 block text-sm font-medium text-slate-700"
            >
              Phone number
            </label>
            <input
              id="phone_number"
              name="phone_number"
              type="tel"
              required
              value={form.phone_number}
              onChange={updateField}
              placeholder="+91..."
              className="w-full rounded-lg border border-slate-300 px-4 py-3"
            />
          </div>
        </div>

        <div>
          <label
            htmlFor="password"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Password
          </label>
          <input
            id="password"
            name="password"
            type="password"
            required
            minLength={8}
            maxLength={128}
            autoComplete="new-password"
            value={form.password}
            onChange={updateField}
            className="w-full rounded-lg border border-slate-300 px-4 py-3"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label
              htmlFor="date_of_birth"
              className="mb-1 block text-sm font-medium text-slate-700"
            >
              Date of birth
            </label>
            <input
              id="date_of_birth"
              name="date_of_birth"
              type="date"
              required
              max={new Date().toISOString().slice(0, 10)}
              value={form.date_of_birth}
              onChange={updateField}
              className="w-full rounded-lg border border-slate-300 px-4 py-3"
            />
          </div>
          <div>
            <label
              htmlFor="gender"
              className="mb-1 block text-sm font-medium text-slate-700"
            >
              Gender
            </label>
            <select
              id="gender"
              name="gender"
              required
              value={form.gender}
              onChange={updateField}
              className="w-full rounded-lg border border-slate-300 px-4 py-3"
            >
              <option value="male">Male</option>
              <option value="female">Female</option>
              <option value="other">Other</option>
            </select>
          </div>
        </div>

        <div>
          <label
            htmlFor="blood_group"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Blood group
          </label>
          <select
            id="blood_group"
            name="blood_group"
            value={form.blood_group}
            onChange={updateField}
            className="w-full rounded-lg border border-slate-300 px-4 py-3"
          >
            <option value="">Prefer not to say</option>
            {["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].map((group) => (
              <option key={group} value={group}>
                {group}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="address"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Address
          </label>
          <textarea
            id="address"
            name="address"
            required
            minLength={5}
            maxLength={250}
            rows={2}
            value={form.address}
            onChange={updateField}
            className="w-full rounded-lg border border-slate-300 px-4 py-3"
          />
        </div>

        <div>
          <label
            htmlFor="hospital_id"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Hospital
          </label>
          <select
            id="hospital_id"
            name="hospital_id"
            required
            disabled={loadingHospitals}
            value={form.hospital_id}
            onChange={updateField}
            className="w-full rounded-lg border border-slate-300 px-4 py-3 disabled:bg-slate-100"
          >
            <option value="">
              {loadingHospitals
                ? "Loading hospitals..."
                : "Select your hospital"}
            </option>
            {hospitals.map((hospital) => (
              <option key={hospital.id} value={hospital.id}>
                {hospital.name}
                {hospital.address ? ` — ${hospital.address}` : ""}
              </option>
            ))}
          </select>
          {!loadingHospitals && hospitals.length === 0 && (
            <p className="mt-1 text-sm text-amber-700">
              No active hospitals are currently available for registration.
            </p>
          )}
        </div>

        <div className="border-t border-slate-200 pt-4">
          <h2 className="font-semibold text-slate-900">Emergency contact</h2>
          <div className="mt-3 grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="emergency_name"
                className="mb-1 block text-sm font-medium text-slate-700"
              >
                Contact name
              </label>
              <input
                id="emergency_name"
                name="emergency_name"
                required
                minLength={2}
                value={form.emergency_name}
                onChange={updateField}
                className="w-full rounded-lg border border-slate-300 px-4 py-3"
              />
            </div>
            <div>
              <label
                htmlFor="emergency_relationship"
                className="mb-1 block text-sm font-medium text-slate-700"
              >
                Relationship
              </label>
              <input
                id="emergency_relationship"
                name="emergency_relationship"
                required
                minLength={2}
                value={form.emergency_relationship}
                onChange={updateField}
                className="w-full rounded-lg border border-slate-300 px-4 py-3"
              />
            </div>
          </div>
          <div className="mt-4">
            <label
              htmlFor="emergency_phone"
              className="mb-1 block text-sm font-medium text-slate-700"
            >
              Emergency contact phone
            </label>
            <input
              id="emergency_phone"
              name="emergency_phone"
              type="tel"
              required
              value={form.emergency_phone}
              onChange={updateField}
              placeholder="+91..."
              className="w-full rounded-lg border border-slate-300 px-4 py-3"
            />
          </div>
        </div>

        {error && (
          <p
            role="alert"
            className="rounded-lg bg-red-50 p-3 text-sm text-red-700"
          >
            {error}
          </p>
        )}
        {success && (
          <p
            role="status"
            className="rounded-lg bg-green-50 p-3 text-sm text-green-700"
          >
            {success}
          </p>
        )}

        <button
          type="submit"
          disabled={submitting || loadingHospitals || hospitals.length === 0}
          className="w-full rounded-lg bg-blue-700 px-4 py-3 font-semibold text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {submitting ? "Creating account..." : "Create patient account"}
        </button>
      </form>

      <p className="mt-6 text-center text-sm text-slate-600">
        Already registered?{" "}
        <Link
          to="/patient/login"
          className="font-semibold text-blue-700 hover:underline"
        >
          Patient sign in
        </Link>
      </p>
    </PatientAuthLayout>
  );
}
