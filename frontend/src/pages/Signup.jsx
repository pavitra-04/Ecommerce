import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import GoogleAuthButton from "../components/GoogleAuthButton";
import { saveTokens } from "../utils/auth";

function Signup() {
  const BASE = import.meta.env.VITE_DJANGO_BASE_URL;
  const [form, setForm] = useState({ username: "", email: "", password: "", password2: "" });
  const [step, setStep] = useState("signup"); // "signup" | "verify"
  const [otp, setOtp] = useState("");
  const [cooldown, setCooldown] = useState(0);
  const [msg, setMsg] = useState("");
  const nav = useNavigate();

  // Tick down the 60s resend timer one second at a time
  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setTimeout(() => setCooldown((prev) => prev - 1), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  const handleChange = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  const handleSubmit = async (e) => {
    e.preventDefault();
    setMsg("");
    try {
      const res = await fetch(`${BASE}/api/register/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });
      const data = await res.json();
      if (res.ok) {
        setStep("verify");
        setCooldown(60);
        setMsg(data.message || "OTP sent to your email.");
      } else {
        setMsg(
          data.email?.[0] ||
          data.username?.[0] ||
          data.password?.[0] ||
          data.non_field_errors?.[0] ||
          data.error ||
          "Signup failed"
        );
      }
    } catch (err) {
      console.error(err);
      setMsg("Signup failed");
    }
  };

  const handleVerifyOTP = async (e) => {
    e.preventDefault();
    setMsg("");
    try {
      const res = await fetch(`${BASE}/api/verify-otp/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: form.email, otp }),
      });
      const data = await res.json();
      if (res.ok) {
        saveTokens(data);
        setMsg("Email verified! Redirecting...");
        setTimeout(() => nav("/"), 800);
      } else {
        setMsg(data.error || data.otp?.[0] || data.email?.[0] || "Verification failed");
      }
    } catch (err) {
      console.error(err);
      setMsg("Verification failed");
    }
  };

  const handleResendOTP = async () => {
    setMsg("");
    try {
      const res = await fetch(`${BASE}/api/resend-otp/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: form.email }),
      });
      const data = await res.json();
      if (res.ok) {
        setCooldown(60);
        setMsg(data.message || "A new OTP has been sent.");
      } else {
        setMsg(data.error || "Could not resend OTP");
      }
    } catch (err) {
      console.error(err);
      setMsg("Could not resend OTP");
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-6">
      <div className="max-w-md w-full bg-white p-6 rounded shadow">
        {step === "signup" ? (
          <>
            <h2 className="text-2xl font-bold mb-4">Signup</h2>
            <form onSubmit={handleSubmit} className="space-y-3">
              <input name="username" onChange={handleChange} value={form.username} placeholder="Username" required className="w-full p-2 border rounded" />
              <input name="email" type="email" onChange={handleChange} value={form.email} placeholder="Email" required className="w-full p-2 border rounded" />
              <input name="password" type="password" onChange={handleChange} value={form.password} placeholder="Password" required className="w-full p-2 border rounded" />
              <input name="password2" type="password" onChange={handleChange} value={form.password2} placeholder="Confirm Password" required className="w-full p-2 border rounded" />
              <button className="w-full bg-blue-600 text-white py-2 rounded">Create Account</button>
            </form>

            <div className="my-4 flex items-center gap-2">
              <hr className="flex-1 border-gray-300" />
              <span className="text-xs text-gray-500">OR</span>
              <hr className="flex-1 border-gray-300" />
            </div>

            <GoogleAuthButton setMsg={setMsg} />
          </>
        ) : (
          <>
            <h2 className="text-2xl font-bold mb-2">Verify Your Email</h2>
            <p className="text-sm text-gray-600 mb-4">
              Enter the 6-digit code sent to <span className="font-medium">{form.email}</span>
            </p>
            <form onSubmit={handleVerifyOTP} className="space-y-3">
              <input
                type="text"
                inputMode="numeric"
                maxLength={6}
                value={otp}
                onChange={(e) => setOtp(e.target.value)}
                placeholder="Enter 6-digit OTP"
                required
                className="w-full p-2 border rounded tracking-widest text-center text-lg"
              />
              <button className="w-full bg-blue-600 text-white py-2 rounded">Verify OTP</button>
            </form>

            <button
              type="button"
              onClick={handleResendOTP}
              disabled={cooldown > 0}
              className="mt-3 w-full text-sm text-blue-600 disabled:text-gray-400"
            >
              {cooldown > 0 ? `Resend OTP in ${cooldown}s` : "Resend OTP"}
            </button>
          </>
        )}

        {msg && <p className="mt-3 text-sm">{msg}</p>}
      </div>
    </div>
  );
}

export default Signup;