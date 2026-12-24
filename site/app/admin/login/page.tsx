import { signIn } from "../actions";
import SubmitForm from "../SubmitForm";

export default function Login() {
  return (
    <>
      <h1>Sign in</h1>
      <p className="muted">Only accounts listed as admins in the site database can sign in.</p>
      <SubmitForm action={signIn} button="Sign in">
        <div className="field">
          <label htmlFor="email">Email</label>
          <input id="email" name="email" type="email" required autoComplete="username" />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input id="password" name="password" type="password" required autoComplete="current-password" />
        </div>
      </SubmitForm>
    </>
  );
}
