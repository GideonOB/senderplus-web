// src/App.jsx
import { BrowserRouter as Router, Routes, Route, Link } from "react-router-dom";
import AuthLandingPage from "./pages/AuthLandingPage";
import ConfirmCodePage from "./pages/ConfirmCodePage";
import HomePage from "./pages/HomePage";
import SubmitPage from "./pages/SubmitPage";
import TrackPage from "./pages/TrackPage";
import { DeliveryDetailPage, MyDeliveriesPage } from "./pages/MyDeliveriesPage";
import SupportPage, { SupportDetailPage } from "./pages/SupportPage";
import AddressesPage from "./pages/AddressesPage";
import CustomerLayout from "./components/CustomerLayout";
import PasswordRecoveryPage from "./pages/PasswordRecoveryPage";
import LinkAccountPage from "./pages/LinkAccountPage";
import { ThemeProvider } from "./themeContext";
import { AuthProvider } from "./authContext";
import ProtectedRoute from "./components/ProtectedRoute";
import LoginPage from "./pages/LoginPage";
import SignupPage from "./pages/SignupPage";
import ProfilePage from "./pages/ProfilePage";
import AuthCallbackPage from "./pages/AuthCallbackPage";
import EmailConfirmationPage from "./pages/EmailConfirmationPage";
import { AUTH_PROVIDER } from "./auth/config";

function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <Router>
          <Routes>
            <Route path="/" element={<AuthLandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/signup" element={<SignupPage />} />
            <Route path="/confirm" element={AUTH_PROVIDER === "supabase" ? <EmailConfirmationPage /> : <ConfirmCodePage />} />
            <Route path="/auth/callback" element={<AuthCallbackPage />} />
            {AUTH_PROVIDER === "supabase" && <>
              <Route path="/forgot-password" element={<PasswordRecoveryPage key="request" />} />
              <Route path="/auth/recovery" element={<PasswordRecoveryPage key="callback" callback />} />
              <Route path="/link-account" element={<LinkAccountPage />} />
            </>}

            <Route
              path="/home"
              element={
                <ProtectedRoute>
                  <HomePage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/submit"
              element={
                <ProtectedRoute>
                  <SubmitPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/submit-success"
              element={
                <ProtectedRoute>
                  <main className="auth-shell"><section className="auth-card space-y-4 p-7">
                    <h1 className="text-2xl font-bold">No booking receipt at this link</h1>
                    <Link to="/deliveries" className="plush-nav-link">Find a booking in My deliveries</Link>
                  </section></main>
                </ProtectedRoute>
              }
            />
            <Route path="/track" element={<TrackPage />} />
            <Route
              path="/deliveries"
              element={
                <ProtectedRoute>
                  <MyDeliveriesPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/deliveries/:trackingId"
              element={
                <ProtectedRoute>
                  <DeliveryDetailPage />
                </ProtectedRoute>
              }
            />
            <Route path="/support" element={<SupportPage />} />
            <Route path="/support/:reference" element={<ProtectedRoute><SupportDetailPage /></ProtectedRoute>} />
            <Route path="/addresses" element={<ProtectedRoute><AddressesPage /></ProtectedRoute>} />
            <Route path="*" element={<CustomerLayout>
              <h1 className="text-3xl font-bold">Page not found</h1>
              <Link to="/" className="plush-nav-link">Go to Sender+</Link>
            </CustomerLayout>} />
            <Route
              path="/profile"
              element={
                <ProtectedRoute>
                  <ProfilePage />
                </ProtectedRoute>
              }
            />
          </Routes>
        </Router>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
