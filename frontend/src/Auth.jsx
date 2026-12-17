import { useState } from "react";
import { Database, Lock, Mail, User, Sparkles } from "lucide-react";
import "./Auth.css";

const API = import.meta.env.VITE_API_URL || "http://127.0.0.1:8001";

export default function Auth({ onAuthenticated }) {
  const [mode, setMode] = useState("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setLoading(true);
    setMessage("");

    try {
      const endpoint = mode === "login" ? "/auth/login" : "/auth/register";

      const body = mode === "login"
        ? { email, password }
        : { name, email, password };

      const response = await fetch(API + endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });

      const json = await response.json();

      if (!response.ok) {
        throw new Error(
          typeof json.detail === "string"
            ? json.detail
            : "Please check your details and try again."
        );
      }

      onAuthenticated({ ...json, email });
    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-screen">
      <div className="auth-card">
        <div className="auth-logo">
          <Database size={30} />
        </div>

        <div className="auth-brand">DataPilot <span>AI</span></div>

        <div className="auth-tagline">
          <Sparkles size={15} /> INTELLIGENT DATA PLATFORM
        </div>

        <h1>{mode === "login" ? "Welcome back" : "Create your account"}</h1>

        <p className="auth-description">
          {mode === "login"
            ? "Sign in to access your intelligent data workspace."
            : "Join DataPilot AI and start improving your datasets."}
        </p>

        <form onSubmit={submit}>
          {mode === "register" && (
            <label className="auth-field">
              <span>Full name</span>
              <div>
                <User size={18} />
                <input
                  value={name}
                  onChange={e => setName(e.target.value)}
                  placeholder="Enter your name"
                  required
                />
              </div>
            </label>
          )}

          <label className="auth-field">
            <span>Email address</span>
            <div>
              <Mail size={18} />
              <input
                type="email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                placeholder="Enter your email"
                required
              />
            </div>
          </label>

          <label className="auth-field">
            <span>Password</span>
            <div>
              <Lock size={18} />
              <input
                type="password"
                value={password}
                onChange={e => setPassword(e.target.value)}
                placeholder="Enter your password"
                minLength={mode === "register" ? 10 : 1}
                maxLength={128}
                required
              />
            </div>
          </label>

          {message && <div className="auth-error">{message}</div>}

          <button className="auth-submit" disabled={loading}>
            {loading
              ? "Please wait..."
              : mode === "login"
                ? "Sign In"
                : "Create Account"}
          </button>
        </form>

        <div className="auth-switch">
          {mode === "login"
            ? "Don't have an account?"
            : "Already have an account?"}

          <button onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setMessage("");
          }}>
            {mode === "login" ? "Create account" : "Sign in"}
          </button>
        </div>

        <div className="auth-footer">
          DATAPILOT AI · VERSION 2.2.0
        </div>
      </div>
    </div>
  );
}
