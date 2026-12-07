import { useState } from "react";
import { Dialog } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { useSend } from "@/hooks/useApi";

export function ChangePasswordDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const send = useSend("post", "/auth/change-password", {
    onSuccess: () => {
      setCurrent(""); setNext(""); setConfirm("");
      onClose();
    },
  });
  const mismatch = confirm.length > 0 && next !== confirm;

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Change password"
      description="At least 12 characters with upper, lower, digit and symbol."
      footer={
        <>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button loading={send.isPending} disabled={!current || !next || mismatch} onClick={() => send.mutate({ current_password: current, new_password: next })}>
            Update
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <Field label="Current password"><Input type="password" value={current} onChange={(e) => setCurrent(e.target.value)} autoComplete="current-password" /></Field>
        <Field label="New password"><Input type="password" value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" /></Field>
        <Field label="Confirm new password" hint={mismatch ? "Passwords don't match" : undefined}>
          <Input type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" />
        </Field>
      </div>
    </Dialog>
  );
}
