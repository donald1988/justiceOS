"use client";

import type { ContractDetail, ContractPreview, ContractSigner } from "@/lib/contracts";
import { useI18n } from "@/lib/i18n";

const BRACKETED = /(\[[^\]\n]{1,80}\])/g;
const IS_BRACKETED = /^\[[^\]\n]{1,80}\]$/;

/** Paints fields that still need a value ("[Effective date]") so they're easy to spot. */
function Highlighted({ text, missing }: { text: string; missing: Set<string> }) {
  return (
    <>
      {text.split(BRACKETED).map((part, index) =>
        IS_BRACKETED.test(part) && missing.has(part.slice(1, -1)) ? (
          <mark className="contract-missing" key={index}>
            {part}
          </mark>
        ) : (
          <span key={index}>{part}</span>
        )
      )}
    </>
  );
}

/** The contract as the client will see it: firm letterhead, numbered sections and signatures. */
export default function ContractDocument({
  preview,
  branding,
  firmName,
  logoUrl,
  signers = [],
}: {
  preview: ContractPreview;
  branding: ContractDetail["branding"];
  firmName: string;
  logoUrl?: string;
  signers?: ContractSigner[];
}) {
  const { t } = useI18n();
  const missing = new Set(preview.missing);
  const accent = { "--contract-accent": branding.accent_color } as React.CSSProperties;

  return (
    <article className="contract-document" lang={preview.language} style={accent}>
      <header className="contract-letterhead">
        {branding.has_logo && logoUrl ? (
          // eslint-disable-next-line @next/next/no-img-element -- authenticated API image, not a static asset
          <img alt="" className="contract-logo" src={logoUrl} />
        ) : (
          <span />
        )}
        <div className="contract-firm">
          <strong>{firmName}</strong>
          {branding.letterhead && <p>{branding.letterhead}</p>}
        </div>
      </header>
      <h2 className="contract-title">
        <Highlighted missing={missing} text={preview.title} />
      </h2>
      {preview.sections.map((section, index) => (
        <section className="contract-section" key={section.id}>
          {section.heading && (
            <h3>
              {index + 1}. <Highlighted missing={missing} text={section.heading} />
            </h3>
          )}
          {section.body && (
            <p>
              <Highlighted missing={missing} text={section.body} />
            </p>
          )}
        </section>
      ))}
      {signers.length > 0 && (
        <section className="contract-signatures">
          <h3>{t("ct.signatures")}</h3>
          {signers.map((signer) => (
            <div className="contract-signature" key={signer.id}>
              <span className="subtle small-note">
                {signer.role === "CLIENT" ? t("ct.role.CLIENT") : t("ct.role.FIRM")}: {signer.name}
              </span>
              {signer.status === "SIGNED" ? (
                <>
                  <span className="contract-signed-name">{signer.typed_name}</span>
                  <span className="subtle small-note">
                    {t("ct.signedOn", { date: new Date(signer.signed_at ?? "").toLocaleString() })}
                  </span>
                </>
              ) : (
                <span className="subtle small-note">
                  {signer.status === "DECLINED" ? t("ct.signer.DECLINED") : t("ct.signer.PENDING")}
                </span>
              )}
            </div>
          ))}
        </section>
      )}
      {branding.footer && <footer className="contract-footer">{branding.footer}</footer>}
    </article>
  );
}
