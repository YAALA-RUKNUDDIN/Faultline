import React from 'react';

export const BrandMark: React.FC<{ size?: number }> = ({ size = 30 }) => (
  <svg
    viewBox="0 0 48 48"
    width={size}
    height={size}
    role="img"
    aria-label="FAULTLINE mark"
    style={{ flexShrink: 0 }}
  >
    <path fill="currentColor" d="M6 6H40L32 14H15V20H26L18 28H6V6Z" />
    <path fill="var(--accent-vermilion)" d="M23 28L42 9V21L27 36V42H18V33L23 28Z" />
  </svg>
);
