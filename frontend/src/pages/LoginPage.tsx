import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { login, me } from "../api/endpoints";
import { useAuth } from "../hooks/useAuth";
import { loginSchema, type LoginInput } from "../schemas/forms";

export default function LoginPage() {
  const nav = useNavigate();
  const { signIn } = useAuth();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
    setError,
  } = useForm<LoginInput>({ resolver: zodResolver(loginSchema) });

  const submit = async (v: LoginInput) => {
    try {
      const { access_token } = await login(v.username, v.password);
      localStorage.setItem("fesem_token", access_token);
      const u = await me();
      signIn(access_token, {
        user_id: u.id, full_name: u.full_name, role: u.role,
      });
      nav("/");
    } catch (e: any) {
      setError("password", { message: e?.response?.data?.detail ?? "Login failed" });
    }
  };

  return (
    <div style={{ display: "grid", placeItems: "center", minHeight: "100vh" }}>
      <form className="card" style={{ width: 380 }} onSubmit={handleSubmit(submit)}>
        <div className="h1">FESEM Calibration</div>
        <div className="muted" style={{ marginBottom: 14 }}>
          ISO 16700 / ISO 17025
        </div>
        <div className="field">
          <label>Username</label>
          <input {...register("username")} autoFocus />
          {errors.username && <div className="error">{errors.username.message}</div>}
        </div>
        <div className="field">
          <label>Password</label>
          <input type="password" {...register("password")} />
          {errors.password && <div className="error">{errors.password.message}</div>}
        </div>
        <button disabled={isSubmitting} style={{ width: "100%" }}>
          {isSubmitting ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </div>
  );
}
