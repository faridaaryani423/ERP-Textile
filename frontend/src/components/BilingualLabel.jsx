import React from "react";

export const BilingualLabel = ({ en, id, className = "", size = "md" }) => {
  const sizes = {
    sm: { en: "text-xs font-semibold", id: "text-[9px]" },
    md: { en: "text-sm font-semibold", id: "text-[10px]" },
    lg: { en: "text-base font-bold", id: "text-[11px]" },
  };
  const s = sizes[size] || sizes.md;
  return (
    <div className={`flex flex-col leading-tight ${className}`}>
      <span className={`${s.en}`}>{en}</span>
      <span className={`${s.id} tracking-[0.18em] uppercase text-muted-foreground`}>
        {id}
      </span>
    </div>
  );
};

export default BilingualLabel;
