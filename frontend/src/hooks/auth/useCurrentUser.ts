// src/hooks/auth/useCurrentUser.ts
// Angemeldeter Benutzer für Navigation und Hinweis zur E-Mail-Bestätigung.

import { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { getCurrentUser } from '../../services/authApi';
import type { CurrentUser } from '../../types/auth';

export function useCurrentUser(): CurrentUser | null {
  const { token } = useAuth();
  const { pathname } = useLocation();
  const [user, setUser] = useState<CurrentUser | null>(null);
  const loadedToken = useRef<string | null>(null);

  useEffect(
    function loadUser() {
      if (loadedToken.current !== token) setUser(null);
      // Bei jedem Seitenwechsel nur neu laden, solange die Adresse noch nicht bestätigt ist.
      else if (user?.email_verified) return;
      loadedToken.current = token;
      if (!token) return;

      let isCancelled = false;
      getCurrentUser()
        .then((loadedUser) => {
          if (!isCancelled) setUser(loadedUser);
        })
        .catch((error) => console.error('Fehler beim Laden des Benutzers:', error));
      return () => {
        isCancelled = true;
      };
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps -- user würde bei unbestätigter Adresse endlos neu laden
    [token, pathname]
  );

  return user;
}
