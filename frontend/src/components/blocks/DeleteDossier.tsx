import { Trash2 } from 'lucide-react';
import { useState } from 'react';
import { api } from '../../services/api';
import { Button } from '../ui/Button';
import { ConfirmDialog } from '../ui/Overlay';
import { useToast } from '../ui/Toast';

/** Suppression définitive d'un dossier vide, après confirmation. */
export function DeleteDossier({
  name,
  path,
  onDeleted,
}: {
  name: string;
  path: string;
  onDeleted: () => Promise<unknown>;
}) {
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const remove = async () => {
    setBusy(true);
    try {
      await api.del(path);
      setAsking(false);
      toast.show('success', `Dossier « ${name} » supprimé`);
      await onDeleted();
    } catch (e) {
      toast.show('error', e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Button
        size="sm"
        variant="ghost"
        className="text-red-600 dark:text-red-400"
        icon={<Trash2 className="size-4" />}
        onClick={() => setAsking(true)}
      >
        Supprimer
      </Button>
      <ConfirmDialog
        open={asking}
        title="Supprimer le dossier"
        confirmLabel="Supprimer définitivement"
        danger
        busy={busy}
        onConfirm={() => void remove()}
        onClose={() => setAsking(false)}
      >
        {`Le dossier vide « ${name} » sera effacé définitivement.`}
      </ConfirmDialog>
    </>
  );
}
