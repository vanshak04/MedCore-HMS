import { Routes, Route, Navigate, useParams, useNavigate } from "react-router";
import type { ReactNode } from "react";
import { useAuth } from "./context/AuthContext";

import Login from "./pages/Login";
import LandingPage from "./pages/LandingPage";
import Appointments from "./pages/Appointments";
import DoctorAvailability from "./pages/DoctorAvailability";
import Encounters from "./pages/Encounters";
import Vitals from "./pages/Vitals";
import Prescriptions from "./pages/Prescriptions";
import LabOrders from "./pages/LabOrders";
import RadiologyOrders from "./pages/RadiologyOrders";
import Billing from "./pages/Billing";
import PatientPortal from "./pages/PatientPortal";
import Notifications from "./pages/Notifications";
import PatientManagement from "./pages/PatientManagement";
import DepartmentManagement from "./pages/DepartmentManagement";
import HospitalManagement from "./pages/HospitalManagement";
import StaffManagement from "./pages/StaffManagement";
import DoctorProfileManagement from "./pages/DoctorProfileManagement";
import Pharmacy from "./pages/Pharmacy";

import GlobalSearch from "./components/GlobalSearch";
import DashboardHome from "./components/DashboardHome";
import NotificationBell from "./components/NotificationBell";
import { PatientLogin, PatientRegister } from "./pages/PatientAuth";

const rolePermissions: Record<string, string[]> = {
  super_admin: ["hospitals", "notifications"],
  hospital_admin: [
    "patients",
    "departments",
    "staff",
    "appointments",
    "billing",
    "notifications",
    "doctor-profiles",
  ],
  doctor: [
    "appointments",
    "availability",
    "encounters",
    "vitals",
    "prescriptions",
    "lab-orders",
    "radiology-orders",
    "notifications",
    "doctor-profiles",
  ],
  nurse: ["appointments", "vitals", "notifications"],
  receptionist: ["patients", "appointments", "billing", "notifications"],
  lab_technician: ["lab-orders", "notifications"],
  pharmacist: ["prescriptions", "pharmacy", "notifications"],
  accountant: ["billing", "notifications"],
  patient: ["appointments", "prescriptions", "patient-portal", "notifications"],
  radiology_technician: ["radiology-orders", "notifications"],
  radiologist: ["radiology-orders", "notifications"],
};

type NavigationItem = {
  permission: string;
  label: string;
  path: string;
};

const navigationItems: NavigationItem[] = [
  {
    permission: "hospitals",
    label: "Manage Hospitals",
    path: "/hospitals",
  },
  {
    permission: "patients",
    label: "Manage Patients",
    path: "/patients",
  },
  {
    permission: "departments",
    label: "Manage Departments",
    path: "/departments",
  },
  {
    permission: "staff",
    label: "Manage Staff",
    path: "/staff",
  },
  {
    permission: "doctor-profiles",
    label: "Doctor Profiles",
    path: "/doctor-profiles",
  },
  {
    permission: "appointments",
    label: "Appointments",
    path: "/appointments",
  },
  {
    permission: "availability",
    label: "Doctor Availability",
    path: "/doctor/availability",
  },
  {
    permission: "encounters",
    label: "Patient Encounters",
    path: "/encounters",
  },
  {
    permission: "vitals",
    label: "Patient Vitals",
    path: "/vitals",
  },
  {
    permission: "prescriptions",
    label: "Prescriptions",
    path: "/prescriptions",
  },
  {
    permission: "pharmacy",
    label: "Pharmacy Management",
    path: "/pharmacy",
  },
  {
    permission: "lab-orders",
    label: "Laboratory",
    path: "/lab-orders",
  },
  {
    permission: "radiology-orders",
    label: "Radiology",
    path: "/radiology-orders",
  },
  {
    permission: "billing",
    label: "Billing",
    path: "/billing",
  },
  {
    permission: "patient-portal",
    label: "Patient Portal",
    path: "/patient-portal",
  },
  {
    permission: "notifications",
    label: "Notifications",
    path: "/notifications",
  },
];

function LoadingScreen() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-50">
      <p className="text-gray-600">Restoring your session...</p>
    </div>
  );
}

function LoginRoute() {
  const { user, accessToken, isInitializing } = useAuth();

  if (isInitializing) {
    return <LoadingScreen />;
  }

  if (user && accessToken && rolePermissions[user.role]) {
    return <Navigate to="/dashboard" replace />;
  }

  return <Login />;
}

function ProtectedRoute({
  children,
  permission,
}: {
  children: ReactNode;
  permission?: string;
}) {
  const { user, accessToken, isInitializing } = useAuth();

  if (isInitializing) {
    return <LoadingScreen />;
  }

  if (!user || !accessToken || !rolePermissions[user.role]) {
    return <Navigate to="/login" replace />;
  }

  if (permission && !rolePermissions[user.role].includes(permission)) {
    return <Navigate to={`/dashboard/${user.role}`} replace />;
  }

  return <>{children}</>;
}

function DashboardIndex() {
  const { user, accessToken, isInitializing } = useAuth();

  if (isInitializing) {
    return <LoadingScreen />;
  }

  if (!user || !accessToken || !rolePermissions[user.role]) {
    return <Navigate to="/login" replace />;
  }

  return <Navigate to={`/dashboard/${user.role}`} replace />;
}

function DashboardRoute() {
  const { user, accessToken, logout, isInitializing } = useAuth();
  const { role } = useParams();
  const navigate = useNavigate();

  if (isInitializing) {
    return <LoadingScreen />;
  }

  if (!user || !accessToken || !rolePermissions[user.role]) {
    return <Navigate to="/login" replace />;
  }

  if (role !== user.role) {
    return <Navigate to={`/dashboard/${user.role}`} replace />;
  }

  const handleLogout = async () => {
    try {
      await logout();
    } finally {
      navigate("/login", { replace: true });
    }
  };

  const visibleNavigation = navigationItems.filter((item) =>
    rolePermissions[user.role].includes(item.permission),
  );

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="border-b bg-white px-6 py-4 shadow-sm">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4">
          <div className="shrink-0">
            <h1 className="text-2xl font-bold text-gray-900">MedCore HMS</h1>
            <p className="mt-1 text-sm capitalize text-gray-500">
              {user.role.replaceAll("_", " ")}
            </p>
          </div>

          <div className="order-3 w-full lg:order-2 lg:w-auto lg:max-w-2xl lg:flex-1 lg:px-8">
            <GlobalSearch />
          </div>

          <div className="flex shrink-0 items-center gap-4">
            <span className="hidden text-sm text-gray-600 sm:block">
              {user.full_name}
            </span>

            <NotificationBell />

            <button
              onClick={handleLogout}
              className="rounded-lg bg-red-600 px-5 py-2 text-white hover:bg-red-700"
            >
              Logout
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-8 px-6 py-8">
        <DashboardHome role={user.role} />

        <section className="space-y-4">
          <div>
            <h2 className="text-lg font-semibold text-gray-900">Modules</h2>
            <p className="mt-1 text-sm text-gray-500">
              Access the modules available for your account.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {visibleNavigation.map((item) => (
              <button
                key={item.permission}
                onClick={() => navigate(item.path)}
                className="flex items-center justify-between rounded-xl border border-gray-200 bg-white px-5 py-4 text-left font-medium text-gray-800 shadow-sm transition hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700"
              >
                <span>{item.label}</span>
                <span aria-hidden="true">→</span>
              </button>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}

function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />

      <Route path="/login" element={<LoginRoute />} />

      <Route path="/patient/login" element={<PatientLogin />} />

      <Route path="/patient/register" element={<PatientRegister />} />

      <Route
        path="/dashboard"
        element={
          <ProtectedRoute>
            <DashboardIndex />
          </ProtectedRoute>
        }
      />

      <Route
        path="/dashboard/:role"
        element={
          <ProtectedRoute>
            <DashboardRoute />
          </ProtectedRoute>
        }
      />

      <Route
        path="/appointments"
        element={
          <ProtectedRoute permission="appointments">
            <Appointments />
          </ProtectedRoute>
        }
      />

      <Route
        path="/doctor/availability"
        element={
          <ProtectedRoute permission="availability">
            <DoctorAvailability />
          </ProtectedRoute>
        }
      />

      <Route
        path="/encounters"
        element={
          <ProtectedRoute permission="encounters">
            <Encounters />
          </ProtectedRoute>
        }
      />

      <Route
        path="/vitals"
        element={
          <ProtectedRoute permission="vitals">
            <Vitals />
          </ProtectedRoute>
        }
      />

      <Route
        path="/prescriptions"
        element={
          <ProtectedRoute permission="prescriptions">
            <Prescriptions />
          </ProtectedRoute>
        }
      />

      <Route
        path="/pharmacy"
        element={
          <ProtectedRoute permission="pharmacy">
            <Pharmacy />
          </ProtectedRoute>
        }
      />

      <Route
        path="/lab-orders"
        element={
          <ProtectedRoute permission="lab-orders">
            <LabOrders />
          </ProtectedRoute>
        }
      />

      <Route
        path="/radiology-orders"
        element={
          <ProtectedRoute permission="radiology-orders">
            <RadiologyOrders />
          </ProtectedRoute>
        }
      />

      <Route
        path="/billing"
        element={
          <ProtectedRoute permission="billing">
            <Billing />
          </ProtectedRoute>
        }
      />

      <Route
        path="/patient-portal"
        element={
          <ProtectedRoute permission="patient-portal">
            <PatientPortal />
          </ProtectedRoute>
        }
      />

      <Route
        path="/notifications"
        element={
          <ProtectedRoute permission="notifications">
            <Notifications />
          </ProtectedRoute>
        }
      />

      <Route
        path="/patients"
        element={
          <ProtectedRoute permission="patients">
            <PatientManagement />
          </ProtectedRoute>
        }
      />

      <Route
        path="/departments"
        element={
          <ProtectedRoute permission="departments">
            <DepartmentManagement />
          </ProtectedRoute>
        }
      />

      <Route
        path="/hospitals"
        element={
          <ProtectedRoute permission="hospitals">
            <HospitalManagement />
          </ProtectedRoute>
        }
      />

      <Route
        path="/staff"
        element={
          <ProtectedRoute permission="staff">
            <StaffManagement />
          </ProtectedRoute>
        }
      />

      <Route
        path="/doctor-profiles"
        element={
          <ProtectedRoute permission="doctor-profiles">
            <DoctorProfileManagement />
          </ProtectedRoute>
        }
      />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default App;
