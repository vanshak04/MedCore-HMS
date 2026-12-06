import { useState, type SubmitEvent } from "react";
import { useNavigate } from "react-router";
import { useAuth } from "../context/AuthContext";

const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

async function readResponse(response: Response) {
  const text = await response.text();

  if (!text) return {};

  try {
    return JSON.parse(text);
  } catch {
    throw new Error("The server returned an invalid response");
  }
}

function Login() {
  const navigate = useNavigate();
  const { setAuth } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (loading) return;

    setLoading(true);
    setError("");

    try {
      const loginResponse = await fetch(`${API_URL}/auth/login`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        credentials: "include",
        body: JSON.stringify({
          email: email.trim(),
          password,
        }),
      });

      const loginData = await readResponse(loginResponse);

      if (!loginResponse.ok) {
        throw new Error(
          typeof loginData.detail === "string"
            ? loginData.detail
            : "Unable to sign in",
        );
      }

      if (
        typeof loginData.access_token !== "string" ||
        !loginData.access_token
      ) {
        throw new Error("Login response did not contain an access token");
      }

      const userResponse = await fetch(`${API_URL}/auth/me`, {
        method: "GET",
        headers: {
          Authorization: `Bearer ${loginData.access_token}`,
        },
        credentials: "include",
      });

      const userData = await readResponse(userResponse);

      if (!userResponse.ok) {
        throw new Error(
          typeof userData.detail === "string"
            ? userData.detail
            : "Unable to retrieve user details",
        );
      }

      const normalizedUser = {
        ...userData,
        id: userData.id ?? userData._id,
      };

      if (!normalizedUser.id || !normalizedUser.role) {
        throw new Error("The server returned incomplete user details");
      }

      setAuth(loginData.access_token, normalizedUser);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main
      className="relative flex min-h-screen items-center justify-center overflow-hidden bg-cover bg-center px-4 py-10 sm:px-6"
      style={{ backgroundImage: "url('/medcore-hospital-bg.png')" }}
    >
      <div className="absolute inset-0 bg-gradient-to-r from-sky-950/65 via-sky-900/35 to-slate-900/20" />

      <div className="relative z-10 grid w-full max-w-6xl overflow-hidden rounded-[2rem] border border-white/40 bg-white/20 shadow-2xl shadow-slate-950/30 backdrop-blur-sm lg:grid-cols-[1.05fr_0.95fr]">
        <section className="hidden flex-col justify-between p-12 text-white lg:flex">
          <div>
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-white/40 bg-white/20 text-3xl shadow-lg backdrop-blur">
              ✚
            </div>

            <p className="mt-8 text-sm font-bold uppercase tracking-[0.25em] text-cyan-100">
              Connected care. Smarter operations.
            </p>

            <h2 className="mt-4 max-w-lg text-5xl font-extrabold leading-tight">
              Welcome to a more connected healthcare experience.
            </h2>

            <p className="mt-6 max-w-md text-base leading-8 text-white/90">
              Access the tools that bring hospital teams, patient information
              and essential workflows together.
            </p>
          </div>

          <p className="text-sm font-medium text-white/75">
            MedCore Hospital Management System
          </p>
        </section>

        <section className="flex flex-col gap-2 bg-white/95 p-7 shadow-xl backdrop-blur-xl sm:p-10 lg:p-12">
          <div className="mb-2 flex items-center gap-3">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-teal-600 text-2xl font-bold text-white shadow-lg shadow-teal-200">
              ✚
            </span>

            <div>
              <h1 className="text-2xl font-extrabold text-slate-900">
                MedCore Login
              </h1>
              <p className="text-xs font-semibold uppercase tracking-wider text-teal-700">
                Hospital Management System
              </p>
            </div>
          </div>

          <p className="mt-2 text-sm text-gray-500">
            Sign in to your MedCore account
          </p>

          <form className="flex flex-col gap-4" onSubmit={handleSubmit}>
            <div className="flex flex-col gap-2">
              <label
                className="mt-2 text-sm font-medium text-gray-700"
                htmlFor="email"
              >
                Email Address
              </label>

              <input
                className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 outline-none transition focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
                id="email"
                type="email"
                placeholder="Enter your email address"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => {
                  setEmail(event.target.value);
                  setError("");
                }}
                disabled={loading}
              />
            </div>

            <div className="flex flex-col gap-2">
              <label
                className="text-sm font-medium text-gray-700"
                htmlFor="password"
              >
                Password
              </label>

              <input
                className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 outline-none transition focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
                id="password"
                type="password"
                placeholder="Enter your password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => {
                  setPassword(event.target.value);
                  setError("");
                }}
                disabled={loading}
              />
            </div>

            {error && (
              <p className="text-center text-sm text-red-600">{error}</p>
            )}

            <div className="flex justify-end">
              <a
                href="/forgot-password"
                className="text-sm font-semibold text-teal-700 hover:text-teal-800 hover:underline"
              >
                Forgot your password?
              </a>
            </div>

            <button
              disabled={loading}
              type="submit"
              className="w-full rounded-xl bg-teal-600 py-3.5 font-bold text-white shadow-lg shadow-teal-200 transition hover:-translate-y-0.5 hover:bg-teal-700 disabled:cursor-not-allowed disabled:opacity-70"
            >
              {loading ? "Signing in..." : "Sign In"}
            </button>
          </form>

          <footer>
            <p className="mt-4 text-center text-xs text-gray-500">
              © 2026 MedCore HMS. All rights reserved.
            </p>
          </footer>
        </section>
      </div>
    </main>
  );
}

export default Login;
