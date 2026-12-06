"use client";

import { useState } from "react";
import { PenLine } from "lucide-react";

import SignaturePad from "@/components/signature-pad";
import { useI18n } from "@/lib/i18n";

export type SignPayload = { typed_name: string; consent: boolean; signature_image: string };

/** Consent to sign electronically + typed name (required) + drawn signature (optional). */
export default function SignPanel({
  consentText,
  defaultName,
  busy,
  onSign,
}: {
  consentText: string;
  defaultName: string;
  busy: boolean;
  onSign: (payload: SignPayload) => void;
}) {
  const { t } = useI18n();
  const [typedName, setTypedName] = useState(defaultName);
  const [consent, setConsent] = useState(false);
  const [image, setImage] = useState("");

  return (
    <div className="sign-panel">
      <label className="field-label" htmlFor="sign-typed-name">
        {t("ct.sign.typedName")}
      </label>
      <input
        autoComplete="name"
        className="text-input contract-typed-input"
        id="sign-typed-name"
        onChange={(event) => setTypedName(event.target.value)}
        value={typedName}
      />
      <span className="field-label">{t("ct.sign.draw")}</span>
      <SignaturePad onChange={setImage} />
      <label className="inline-check consent-check">
        <input checked={consent} onChange={(event) => setConsent(event.target.checked)} type="checkbox" />
        <span>{consentText}</span>
      </label>
      <button
        className="new-button"
        disabled={busy || !consent || typedName.trim().length < 2}
        onClick={() => onSign({ typed_name: typedName, consent, signature_image: image })}
        type="button"
      >
        <PenLine size={15} aria-hidden="true" /> {busy ? t("ct.sign.signing") : t("ct.sign.submit")}
      </button>
    </div>
  );
}
