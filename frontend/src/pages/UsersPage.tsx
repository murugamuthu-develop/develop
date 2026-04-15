import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { createUser } from "../api/endpoints";
import { userSchema, type UserInput } from "../schemas/forms";

export default function UsersPage() {
  const form = useForm<UserInput>({
    resolver: zodResolver(userSchema),
    defaultValues: { role: "OPERATOR" },
  });
  const m = useMutation({
    mutationFn: createUser,
    onSuccess: () => form.reset({ role: "OPERATOR" } as any),
  });

  return (
    <>
      <div className="h1">Users (QA Officer only)</div>
      <form className="card" onSubmit={form.handleSubmit((v) => m.mutate(v))}>
        <div className="h2">Create user</div>
        <div className="row">
          <div className="col field">
            <label>Username</label>
            <input {...form.register("username")} />
            {form.formState.errors.username && (
              <div className="error">{form.formState.errors.username.message}</div>
            )}
          </div>
          <div className="col field">
            <label>Full name</label>
            <input {...form.register("full_name")} />
          </div>
          <div className="col field">
            <label>Email</label>
            <input type="email" {...form.register("email")} />
          </div>
          <div className="col field">
            <label>Role</label>
            <select {...form.register("role")}>
              <option value="OPERATOR">Operator</option>
              <option value="SUPERVISOR">Supervisor</option>
              <option value="QA_OFFICER">QA Officer</option>
            </select>
          </div>
          <div className="col field">
            <label>Qualification ref</label>
            <input {...form.register("qualification_ref")} />
          </div>
          <div className="col field">
            <label>Password</label>
            <input type="password" {...form.register("password")} />
            {form.formState.errors.password && (
              <div className="error">{form.formState.errors.password.message}</div>
            )}
          </div>
        </div>
        <button disabled={m.isPending}>Create</button>
        {m.isError && (
          <div className="error">{(m.error as any)?.response?.data?.detail}</div>
        )}
      </form>
    </>
  );
}
