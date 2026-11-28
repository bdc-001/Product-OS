"use client";

import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import { useEffect, useState } from "react";
import { getRepositoryChoice, setRepositoryChoice } from "@/lib/http";
import { platform, type Repository } from "@/lib/platform";

/**
 * The repository a page works on (Codebase, PRDs, Prototypes): its index, branches and code. Shown only when the
 * workspace has more than one repository. The choice is kept per workspace in this browser.
 */
export function RepositorySelect({ onChange }: { onChange?: () => void }) {
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [value, setValue] = useState(0);

  useEffect(() => {
    let alive = true;
    platform
      .repositories()
      .then((data) => {
        if (!alive) return;
        setRepositories(data.repositories);
        const chosen = getRepositoryChoice();
        const known = data.repositories.some((repo) => repo.id === chosen);
        const first = data.repositories.find((repo) => repo.tracked) || data.repositories[0];
        setValue(known ? chosen : first?.id || 0);
        if (!known && first && data.repositories.length > 1) setRepositoryChoice(first.id);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  if (repositories.length < 2) return null;
  return (
    <TextField
      select
      size="small"
      label="Repository"
      value={value || ""}
      onChange={(event) => {
        const id = Number(event.target.value);
        setValue(id);
        setRepositoryChoice(id);
        if (onChange) onChange();
        else window.location.reload();
      }}
      sx={{ minWidth: 180, maxWidth: "100%" }}
    >
      {repositories.map((repo) => (
        <MenuItem key={repo.id} value={repo.id}>
          {repo.name}
          {repo.tracked ? "" : " (not tracked)"}
        </MenuItem>
      ))}
    </TextField>
  );
}
