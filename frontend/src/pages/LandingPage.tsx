import { useState } from "react";
import { useNavigate } from "react-router";

const features = [
  {
    title: "Patient Management",
    description:
      "Maintain organized patient profiles, personal information and medical histories.",
    icon: "👥",
    path: "/patients",
    number: "01",
  },
  {
    title: "Appointment Scheduling",
    description:
      "Coordinate appointments, doctor availability and patient visits.",
    icon: "📅",
    path: "/appointments",
    number: "02",
  },
  {
    title: "Electronic Medical Records",
    description:
      "Keep encounters, clinical notes, vitals and treatment records connected.",
    icon: "📋",
    path: "/encounters",
    number: "03",
  },
  {
    title: "Prescriptions",
    description:
      "Create and manage prescriptions with medication and dosage information.",
    icon: "💊",
    path: "/prescriptions",
    number: "04",
  },
  {
    title: "Laboratory & Radiology",
    description:
      "Manage diagnostic orders and organize investigation workflows.",
    icon: "🔬",
    path: "/lab-orders",
    number: "05",
  },
  {
    title: "Radiology Orders",
    description:
      "Coordinate imaging requests, radiology workflows and diagnostic reports.",
    icon: "🩻",
    path: "/radiology-orders",
    number: "06",
  },
  {
    title: "Billing & Payments",
    description: "Manage invoices, billing records and payment workflows.",
    icon: "💳",
    path: "/billing",
    number: "07",
  },
];

const platformHighlights = [
  {
    icon: "🔐",
    title: "Multi-Tenant Security",
    description: "Hospital-scoped data access and role-based permissions.",
  },
  {
    icon: "⚡",
    title: "Connected Workflows",
    description:
      "Bring appointments, clinical records and hospital operations together.",
  },
  {
    icon: "📊",
    title: "Integrated Billing",
    description:
      "Keep invoices and payment information organized in one workspace.",
  },
];

const workflowSteps = [
  {
    number: "01",
    title: "Register patients",
    description:
      "Create and maintain patient profiles in a centralized system.",
    icon: "👤",
  },
  {
    number: "02",
    title: "Coordinate care",
    description: "Schedule appointments and organize doctor availability.",
    icon: "🩺",
  },
  {
    number: "03",
    title: "Manage treatment",
    description: "Maintain encounters, prescriptions and diagnostic orders.",
    icon: "📋",
  },
  {
    number: "04",
    title: "Manage operations",
    description: "Coordinate pharmacy, billing and payment workflows.",
    icon: "🏥",
  },
];

function LandingPage() {
  const navigate = useNavigate();
  const [showRegistrationNotice, setShowRegistrationNotice] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const scrollToSection = (id: string) => {
    document.getElementById(id)?.scrollIntoView({
      behavior: "smooth",
      block: "start",
    });
    setMobileMenuOpen(false);
  };

  const openFeature = (path: string) => {
    navigate(path);
  };

  return (
    <div className="min-h-screen overflow-hidden bg-white text-slate-900">
      <header className="sticky top-0 z-50 border-b border-teal-100 bg-white/95 backdrop-blur-xl">
        <nav className="mx-auto flex max-w-7xl items-center justify-between px-5 py-4 sm:px-8">
          <button
            onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
            className="flex items-center gap-2.5"
            aria-label="MedCore home"
          >
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-600 text-2xl font-bold text-white shadow-lg shadow-teal-200">
              ✚
            </span>
            <span className="text-xl font-extrabold tracking-tight">
              MedCore
            </span>
          </button>

          <div className="hidden items-center gap-8 text-sm font-semibold text-slate-600 md:flex">
            <button
              onClick={() => scrollToSection("features")}
              className="transition hover:text-teal-700"
            >
              Platform
            </button>
            <button
              onClick={() => scrollToSection("workflow")}
              className="transition hover:text-teal-700"
            >
              How It Works
            </button>
            <button
              onClick={() => scrollToSection("about")}
              className="transition hover:text-teal-700"
            >
              About
            </button>
            <button
              onClick={() => scrollToSection("contact")}
              className="transition hover:text-teal-700"
            >
              Contact
            </button>
          </div>

          <div className="hidden items-center gap-2 lg:flex">
            <button
              onClick={() => navigate("/patient/login")}
              className="rounded-lg border border-teal-200 bg-white px-4 py-2.5 text-sm font-bold text-teal-700 transition hover:bg-teal-50"
            >
              Patient Login
            </button>
            <button
              onClick={() => navigate("/patient/register")}
              className="rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-bold text-white transition hover:bg-blue-800"
            >
              Patient Registration
            </button>
            <button
              onClick={() => setShowRegistrationNotice(true)}
              className="rounded-lg bg-teal-600 px-4 py-2.5 text-sm font-bold text-white shadow-md shadow-teal-100 transition hover:-translate-y-0.5 hover:bg-teal-700"
            >
              Register Hospital
            </button>
            <button
              onClick={() => navigate("/login")}
              className="rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-sm font-bold text-slate-700 transition hover:border-teal-500 hover:text-teal-700"
            >
              Staff Login
            </button>
          </div>

          <button
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            className="rounded-lg border border-slate-200 px-3 py-2 text-xl md:hidden"
            aria-label="Toggle navigation menu"
            aria-expanded={mobileMenuOpen}
          >
            {mobileMenuOpen ? "✕" : "☰"}
          </button>
        </nav>

        {mobileMenuOpen && (
          <div className="border-t border-teal-100 bg-white px-6 py-5 md:hidden">
            <div className="flex flex-col gap-4">
              <button
                onClick={() => scrollToSection("features")}
                className="text-left font-semibold text-slate-700"
              >
                Platform
              </button>
              <button
                onClick={() => scrollToSection("workflow")}
                className="text-left font-semibold text-slate-700"
              >
                How It Works
              </button>
              <button
                onClick={() => scrollToSection("about")}
                className="text-left font-semibold text-slate-700"
              >
                About
              </button>
              <button
                onClick={() => scrollToSection("contact")}
                className="text-left font-semibold text-slate-700"
              >
                Contact
              </button>
              <button
                onClick={() => {
                  setMobileMenuOpen(false);
                  setShowRegistrationNotice(true);
                }}
                className="rounded-lg bg-teal-600 px-5 py-3 font-bold text-white"
              >
                Register Hospital
              </button>
              <button
                onClick={() => navigate("/login")}
                className="rounded-lg border border-slate-200 px-5 py-3 font-bold text-slate-700"
              >
                Staff Login
              </button>
              <button
                onClick={() => {
                  setMobileMenuOpen(false);
                  navigate("/patient/login");
                }}
                className="rounded-lg border border-teal-200 px-5 py-3 font-bold text-teal-700"
              >
                Patient Login
              </button>
              <button
                onClick={() => {
                  setMobileMenuOpen(false);
                  navigate("/patient/register");
                }}
                className="rounded-lg bg-blue-700 px-5 py-3 font-bold text-white"
              >
                Patient Registration
              </button>
            </div>
          </div>
        )}
      </header>

      <main>
        <section
          className="relative isolate overflow-hidden bg-[#effbfa] bg-cover bg-center"
          style={{
            backgroundImage:
              "linear-gradient(90deg, rgba(240,251,250,0.96) 0%, rgba(240,251,250,0.88) 52%, rgba(240,251,250,0.58) 100%), url('/medcore-hospital-bg.png')",
          }}
        >
          <div className="pointer-events-none absolute inset-0 -z-10 bg-gradient-to-b from-white/10 via-transparent to-teal-50/30" />
          <div className="pointer-events-none absolute -left-32 top-20 -z-10 h-80 w-80 rounded-full bg-teal-200/30 blur-3xl" />
          <div className="pointer-events-none absolute -right-32 bottom-0 -z-10 h-96 w-96 rounded-full bg-cyan-200/40 blur-3xl" />

          <div className="relative mx-auto max-w-7xl px-6 pb-20 pt-20 sm:px-8 sm:pb-28 sm:pt-28">
            <div className="mx-auto max-w-4xl text-center">
              <div className="mb-7 inline-flex items-center gap-2 rounded-full border border-teal-200 bg-white/80 px-4 py-2 text-xs font-bold uppercase tracking-wider text-teal-800 shadow-sm">
                <span className="h-2 w-2 rounded-full bg-teal-500" />A smarter
                way to manage healthcare
              </div>

              <h1 className="text-4xl font-extrabold leading-[1.12] tracking-tight text-slate-950 sm:text-6xl lg:text-7xl">
                The Modern Operating System for{" "}
                <span className="text-teal-600">Hospitals.</span>
              </h1>

              <p className="mx-auto mt-7 max-w-2xl text-base leading-8 text-slate-600 sm:text-lg">
                Streamline patient care, appointments, clinical records, billing
                and pharmacy workflows in one connected platform.
              </p>

              <div className="mt-9 flex flex-wrap justify-center gap-4">
                <button
                  onClick={() => setShowRegistrationNotice(true)}
                  className="rounded-xl bg-teal-600 px-8 py-4 font-bold text-white shadow-xl shadow-teal-200 transition hover:-translate-y-1 hover:bg-teal-700"
                >
                  Register Hospital <span className="ml-2">→</span>
                </button>
                <button
                  onClick={() => navigate("/login")}
                  className="rounded-xl border border-slate-300 bg-white px-8 py-4 font-bold text-slate-800 shadow-sm transition hover:-translate-y-1 hover:border-teal-500 hover:text-teal-700"
                >
                  Staff Login
                </button>
                <button
                  onClick={() => navigate("/patient/login")}
                  className="rounded-xl border border-teal-300 bg-white px-8 py-4 font-bold text-teal-800 shadow-sm transition hover:-translate-y-1 hover:bg-teal-50"
                >
                  Patient Login
                </button>
                <button
                  onClick={() => navigate("/patient/register")}
                  className="rounded-xl bg-blue-700 px-8 py-4 font-bold text-white shadow-lg transition hover:-translate-y-1 hover:bg-blue-800"
                >
                  Create Patient Account
                </button>
              </div>

              <p className="mt-5 text-xs font-medium text-slate-500">
                One platform. Connected hospital operations.
              </p>
            </div>

            <div className="mx-auto mt-20 grid max-w-6xl gap-5 md:grid-cols-3">
              {platformHighlights.map((item) => (
                <div
                  key={item.title}
                  className="rounded-2xl border border-white bg-white/90 p-7 shadow-lg shadow-teal-900/5 transition hover:-translate-y-1 hover:shadow-xl"
                >
                  <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-teal-50 text-2xl">
                    {item.icon}
                  </div>
                  <h3 className="mt-6 text-lg font-extrabold text-slate-900">
                    {item.title}
                  </h3>
                  <p className="mt-3 text-sm leading-7 text-slate-600">
                    {item.description}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section
          id="features"
          className="scroll-mt-24 px-6 py-24 sm:px-8 lg:py-28"
        >
          <div className="mx-auto max-w-7xl">
            <div className="mx-auto max-w-2xl text-center">
              <span className="text-xs font-extrabold uppercase tracking-[0.2em] text-teal-700">
                The MedCore Platform
              </span>
              <h2 className="mt-4 text-3xl font-extrabold tracking-tight text-slate-950 sm:text-5xl">
                Everything your hospital needs.
                <span className="text-teal-600"> All connected.</span>
              </h2>
              <p className="mt-5 leading-8 text-slate-600">
                Explore the tools that help bring your hospital's essential
                workflows into one organized digital environment.
              </p>
            </div>

            <div className="mt-16 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {features.map((feature) => (
                <button
                  key={feature.number}
                  onClick={() => openFeature(feature.path)}
                  className="group rounded-2xl border border-slate-200 bg-white p-7 text-left transition duration-300 hover:-translate-y-2 hover:border-teal-300 hover:shadow-2xl hover:shadow-teal-900/10 focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2"
                >
                  <div className="flex items-center justify-between">
                    <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-teal-50 text-3xl transition group-hover:bg-teal-100">
                      {feature.icon}
                    </span>
                    <span className="text-sm font-extrabold tracking-widest text-slate-300">
                      {feature.number}
                    </span>
                  </div>

                  <h3 className="mt-7 text-xl font-extrabold text-slate-900">
                    {feature.title}
                  </h3>
                  <p className="mt-3 min-h-14 text-sm leading-7 text-slate-600">
                    {feature.description}
                  </p>

                  <div className="mt-6 flex items-center gap-2 text-sm font-bold text-teal-700 transition group-hover:gap-4">
                    Explore feature <span>→</span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        </section>

        <section
          id="workflow"
          className="scroll-mt-24 bg-slate-950 px-6 py-24 text-white sm:px-8 lg:py-28"
        >
          <div className="mx-auto max-w-7xl">
            <div className="max-w-2xl">
              <span className="text-xs font-extrabold uppercase tracking-[0.2em] text-teal-400">
                Connected Care
              </span>
              <h2 className="mt-4 text-3xl font-extrabold tracking-tight sm:text-5xl">
                From patient registration to payment.
                <span className="text-teal-400"> One journey.</span>
              </h2>
              <p className="mt-5 leading-8 text-slate-400">
                Organize the key stages of hospital operations through a
                connected workflow.
              </p>
            </div>

            <div className="mt-16 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
              {workflowSteps.map((step) => (
                <div
                  key={step.number}
                  className="border-t border-slate-700 pt-7"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-extrabold tracking-widest text-teal-400">
                      {step.number}
                    </span>
                    <span className="text-3xl">{step.icon}</span>
                  </div>
                  <h3 className="mt-7 text-xl font-bold">{step.title}</h3>
                  <p className="mt-3 text-sm leading-7 text-slate-400">
                    {step.description}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section
          id="about"
          className="scroll-mt-24 bg-[#effbfa] px-6 py-24 sm:px-8 lg:py-28"
        >
          <div className="mx-auto grid max-w-7xl items-center gap-14 lg:grid-cols-2">
            <div>
              <span className="text-xs font-extrabold uppercase tracking-[0.2em] text-teal-700">
                About MedCore
              </span>
              <h2 className="mt-4 text-3xl font-extrabold tracking-tight text-slate-950 sm:text-5xl">
                Better organization.
                <span className="text-teal-600"> Better-connected care.</span>
              </h2>
              <p className="mt-6 leading-8 text-slate-600">
                MedCore HMS is a hospital management platform designed to bring
                patient administration, appointments, clinical workflows and
                financial operations together.
              </p>
              <p className="mt-4 leading-8 text-slate-600">
                With role-based access and hospital-scoped workflows, MedCore
                aims to make everyday hospital operations easier to organize and
                manage.
              </p>
              <button
                onClick={() => navigate("/login")}
                className="mt-8 rounded-xl bg-teal-600 px-7 py-3.5 font-bold text-white shadow-lg shadow-teal-200 transition hover:bg-teal-700"
              >
                Access MedCore →
              </button>
            </div>

            <div className="relative">
              <div className="absolute -inset-4 rounded-[2rem] bg-teal-200/50 blur-2xl" />
              <div className="relative overflow-hidden rounded-3xl bg-white p-8 shadow-2xl shadow-teal-900/10 sm:p-10">
                <div className="flex items-center justify-between border-b border-slate-100 pb-6">
                  <div>
                    <p className="text-sm font-semibold text-slate-500">
                      MedCore HMS
                    </p>
                    <h3 className="mt-1 text-2xl font-extrabold text-slate-900">
                      Connected operations
                    </h3>
                  </div>
                  <span className="text-4xl">✚</span>
                </div>

                <div className="mt-7 space-y-4">
                  {[
                    ["Patient Administration", "👥"],
                    ["Clinical Workflows", "🩺"],
                    ["Diagnostics & Pharmacy", "🔬"],
                    ["Billing & Payments", "💳"],
                  ].map(([label, icon]) => (
                    <div
                      key={label}
                      className="flex items-center gap-4 rounded-xl bg-teal-50/80 p-4"
                    >
                      <span className="text-2xl">{icon}</span>
                      <span className="font-bold text-slate-800">{label}</span>
                      <span className="ml-auto text-teal-600">✓</span>
                    </div>
                  ))}
                </div>

                <div className="mt-7 rounded-2xl bg-gradient-to-r from-teal-600 to-cyan-600 p-6 text-white">
                  <p className="text-sm font-medium text-teal-50">
                    One connected platform
                  </p>
                  <p className="mt-2 text-xl font-extrabold">
                    Hospital workflows, organized.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="px-6 py-24 sm:px-8">
          <div className="mx-auto max-w-6xl overflow-hidden rounded-3xl bg-gradient-to-br from-teal-700 to-cyan-700 px-7 py-16 text-center text-white shadow-2xl shadow-teal-900/20 sm:px-16">
            <span className="text-xs font-extrabold uppercase tracking-[0.2em] text-teal-100">
              Get Started
            </span>
            <h2 className="mx-auto mt-5 max-w-3xl text-3xl font-extrabold tracking-tight sm:text-5xl">
              Bring your hospital workflows together.
            </h2>
            <p className="mx-auto mt-6 max-w-2xl leading-8 text-teal-50">
              Access your MedCore workspace and manage the features available to
              your account.
            </p>
            <div className="mt-9 flex flex-wrap justify-center gap-4">
              <button
                onClick={() => navigate("/login")}
                className="rounded-xl bg-white px-8 py-4 font-extrabold text-teal-800 transition hover:-translate-y-1 hover:bg-teal-50"
              >
                Staff Login →
              </button>
              <button
                onClick={() => setShowRegistrationNotice(true)}
                className="rounded-xl border border-white/50 px-8 py-4 font-bold text-white transition hover:bg-white/10"
              >
                Register Hospital
              </button>
              <button
                onClick={() => navigate("/patient/login")}
                className="rounded-xl border border-white/50 px-8 py-4 font-bold text-white transition hover:bg-white/10"
              >
                Patient Login
              </button>
              <button
                onClick={() => navigate("/patient/register")}
                className="rounded-xl bg-white px-8 py-4 font-bold text-blue-800 transition hover:bg-blue-50"
              >
                Patient Registration
              </button>
            </div>
          </div>
        </section>
      </main>

      <footer
        id="contact"
        className="scroll-mt-24 bg-slate-950 px-6 py-14 text-white sm:px-8"
      >
        <div className="mx-auto grid max-w-7xl gap-12 sm:grid-cols-2 lg:grid-cols-4">
          <div className="lg:col-span-2">
            <button
              onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
              className="flex items-center gap-3"
            >
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-600 text-2xl font-bold">
                ✚
              </span>
              <span className="text-2xl font-extrabold">MedCore</span>
            </button>
            <p className="mt-5 max-w-sm text-sm leading-7 text-slate-400">
              A connected hospital management platform designed to organize
              patient administration, clinical workflows and hospital
              operations.
            </p>
          </div>

          <div>
            <h3 className="font-extrabold">Explore</h3>
            <div className="mt-5 flex flex-col gap-4 text-sm text-slate-400">
              <button
                onClick={() => scrollToSection("features")}
                className="text-left transition hover:text-teal-400"
              >
                Platform Features
              </button>
              <button
                onClick={() => scrollToSection("workflow")}
                className="text-left transition hover:text-teal-400"
              >
                How It Works
              </button>
              <button
                onClick={() => scrollToSection("about")}
                className="text-left transition hover:text-teal-400"
              >
                About MedCore
              </button>
            </div>
          </div>

          <div>
            <h3 className="font-extrabold">Workspace</h3>
            <div className="mt-5 flex flex-col gap-4 text-sm text-slate-400">
              <button
                onClick={() => navigate("/login")}
                className="text-left transition hover:text-teal-400"
              >
                Staff Login
              </button>
              <button
                onClick={() => setShowRegistrationNotice(true)}
                className="text-left transition hover:text-teal-400"
              >
                Register Hospital
              </button>
              <button
                onClick={() => navigate("/patient/login")}
                className="text-left transition hover:text-teal-400"
              >
                Patient Login
              </button>
              <button
                onClick={() => navigate("/patient/register")}
                className="text-left transition hover:text-teal-400"
              >
                Patient Registration
              </button>
            </div>
          </div>
        </div>

        <div className="mx-auto mt-14 max-w-7xl border-t border-slate-800 pt-7 text-sm text-slate-500">
          © {new Date().getFullYear()} MedCore HMS. All rights reserved.
        </div>
      </footer>

      {showRegistrationNotice && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-950/60 p-5 backdrop-blur-sm"
          onClick={() => setShowRegistrationNotice(false)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="registration-title"
            className="w-full max-w-md rounded-3xl bg-white p-8 shadow-2xl"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-teal-50 text-3xl text-teal-700">
              ✚
            </div>
            <h2
              id="registration-title"
              className="mt-6 text-2xl font-extrabold text-slate-900"
            >
              Hospital registration
            </h2>
            <p className="mt-3 leading-7 text-slate-600">
              The hospital registration API is available on the backend, but
              this frontend does not yet include a public registration form.
              Please use staff login if you already have an account.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <button
                onClick={() => {
                  setShowRegistrationNotice(false);
                  navigate("/login");
                }}
                className="flex-1 rounded-xl bg-teal-600 px-5 py-3 font-bold text-white transition hover:bg-teal-700"
              >
                Staff Login
              </button>
              <button
                onClick={() => setShowRegistrationNotice(false)}
                className="rounded-xl border border-slate-200 px-5 py-3 font-bold text-slate-700 transition hover:bg-slate-50"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default LandingPage;
