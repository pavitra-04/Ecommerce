import { GoogleLogin } from "@react-oauth/google";
import { useNavigate } from "react-router-dom";
import { saveTokens } from "../utils/auth";

function GoogleAuthButton({ setMsg }) {
  const BASE = import.meta.env.VITE_DJANGO_BASE_URL;
  const nav = useNavigate();

  const handleSuccess = async (credentialResponse) => {
    setMsg("");
    try {
      const res = await fetch(`${BASE}/api/auth/google/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ credential: credentialResponse.credential }),
      });
      const data = await res.json();

      if (res.ok) {
        saveTokens(data);
        setMsg("Google login successful!");
        setTimeout(() => nav("/"), 800);
      } else {
        setMsg(data.error || "Google login failed");
      }
    } catch (err) {
      console.error(err);
      setMsg("Google login failed");
    }
  };

  return (
    <div className="flex justify-center">
      <GoogleLogin
        onSuccess={handleSuccess}
        onError={() => setMsg("Google sign-in was cancelled or failed")}
      />
    </div>
  );
}

export default GoogleAuthButton;