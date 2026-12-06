import { StatusBanner } from './StatusBanner';

export function ErrorState({
  title = 'Non è stato possibile completare l’operazione',
  message = 'Riprova più tardi.',
}: {
  title?: string;
  message?: string;
}) {
  return <StatusBanner title={title} message={message} tone="error" />;
}
