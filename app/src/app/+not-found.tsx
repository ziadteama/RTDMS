import { Redirect } from 'expo-router';

/** An old or mistyped link opens Sahi, not an error page. */
export default function NotFound() {
  return <Redirect href="/" />;
}
