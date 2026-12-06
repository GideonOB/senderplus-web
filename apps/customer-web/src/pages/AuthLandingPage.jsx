// src/pages/AuthLandingPage.jsx
import React from "react";
import { Link, useNavigate } from "react-router-dom";
import SettingsMenu from "../components/SettingsMenu";

const AuthLandingPage = () => {
    const navigate = useNavigate();
    const handleLogin = () => {
        navigate("/login");
    };

    const handleSignUp = () => {
        navigate("/signup");
    };

    return (
        <div className="relative min-h-screen bg-gradient-to-b from-[#73C2FB] to-[#7E191B] flex items-center justify-center px-4">
            <div className="absolute right-4 top-4">
                <SettingsMenu showLogout={false} />
            </div>
            <div className="welcome-card w-full max-w-md bg-white/10 backdrop-blur-md rounded-2xl shadow-xl p-8 text-center text-white">
                <div className="mb-6">
                    <img
                        src="/senderplus-logo.png"
                        alt="SenderPlus Logo"
                        className="w-52 mx-auto mb-4"
                    />
                    <h1 className="text-2xl font-bold tracking-wide">
                        Welcome to Sender+
                    </h1>
                    <p className="welcome-tagline text-sm text-white/80 mt-1">
                        Bridging Ghana One Package at a Time.
                    </p>
                </div>

                <div className="space-y-3">
                    <button
                        type="button"
                        onClick={handleLogin}
                        className="w-full bg-white text-[#7E191B] font-semibold py-2.5 rounded-full shadow-sm hover:bg-gray-100 transition"
                    >
                        Log In
                    </button>
                    <button
                        type="button"
                        onClick={handleSignUp}
                        className="welcome-secondary-button w-full border border-white/80 text-white font-semibold py-2.5 rounded-full hover:bg-white/10 transition"
                    >
                        Sign Up
                    </button>
                    <Link to="/track" className="inline-block text-sm font-semibold underline">
                        Track a package
                    </Link>
          <Link to="/support" className="plush-nav-link">Help</Link>
                </div>
            </div>
        </div>
    );
};

export default AuthLandingPage;
