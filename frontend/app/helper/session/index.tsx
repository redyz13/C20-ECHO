import { SessionLayout } from '../../../components/layouts/SessionLayout';
import { RouteShell } from '../../../components/navigation/RouteShell';

export default function HelperSession() {
  return (
    <SessionLayout>
      <RouteShell title="Sessione attiva" />
    </SessionLayout>
  );
}
