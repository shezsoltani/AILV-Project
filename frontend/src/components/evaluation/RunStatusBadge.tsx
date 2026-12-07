// src/components/evaluation/RunStatusBadge.tsx
// Farbiges Status-Etikett eines Testlaufs (SCRUM-20).

import React from 'react';
import { runStatusLabel } from '../../utils/evaluationFormat';

export const RunStatusBadge: React.FC<{ status: string }> = ({ status }) => (
  <span className={`evaluation-badge evaluation-badge--${status}`}>{runStatusLabel(status)}</span>
);
