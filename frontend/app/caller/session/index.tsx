import { SessionLayout } from '../../../components/layouts/SessionLayout';
import { RouteShell } from '../../../components/navigation/RouteShell';

export default function CallerSession() {
  return (
    <SessionLayout>
      <RouteShell title="Sessione di ascolto" />
    </SessionLayout>
  );
}
