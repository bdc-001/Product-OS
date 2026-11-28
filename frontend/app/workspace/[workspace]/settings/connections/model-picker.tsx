"use client";

/**
 * Choose a model (or a HeyGen avatar engine) from the provider's own list, loaded live with the workspace's key the
 * first time the field opens. Nothing is suggested from code: the list is what the provider offers this key. Typing
 * is still allowed for servers without a model list; Save and test checks every choice against the list.
 */
import Autocomplete from "@mui/material/Autocomplete";
import CircularProgress from "@mui/material/CircularProgress";
import TextField from "@mui/material/TextField";
import { useState } from "react";
import type { ModelChoice } from "@/lib/platform";

export function ModelPicker({ label, value, onChange, load, blocked, required, disabled, help, ariaLabel }: {
  label?: string;
  value: string;
  onChange: (value: string) => void;
  /** Loads the list (POST /api/connections/{provider}/models). */
  load: () => Promise<ModelChoice[]>;
  /** Why the list cannot load yet (for example "Save the provider first"); shown instead of loading. */
  blocked?: string;
  required?: boolean;
  disabled?: boolean;
  help?: string;
  ariaLabel?: string;
}) {
  const [options, setOptions] = useState<ModelChoice[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function open() {
    if (blocked || loading || options) return;
    setLoading(true);
    setError("");
    try {
      setOptions(await load());
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }

  const ids = (options || []).map((option) => option.id);
  const labelOf = (id: string) => (options || []).find((option) => option.id === id)?.label || id;
  const note = blocked || error || (options && !options.length ? "The provider listed no models for this key. Type the model's name." : "") || help;
  return (
    <Autocomplete
      freeSolo
      size="small"
      options={ids}
      value={value || null}
      inputValue={undefined}
      onOpen={() => void open()}
      onChange={(_, next) => onChange(String(next ?? ""))}
      onInputChange={(_, next, reason) => { if (reason === "input") onChange(next); }}
      getOptionLabel={(id) => String(id)}
      renderOption={(props, id) => {
        const { key, ...rest } = props as typeof props & { key: string };
        const name = labelOf(id);
        return <li key={key} {...rest}>{name !== id ? `${name} · ${id}` : id}</li>;
      }}
      loading={loading}
      disabled={disabled}
      filterOptions={(list, state) => list.filter((id) => (`${id} ${labelOf(id)}`).toLowerCase().includes(state.inputValue.toLowerCase()))}
      renderInput={(params) => (
        <TextField
          {...params}
          label={label}
          required={required}
          placeholder={blocked ? "" : "Choose from the provider's list"}
          helperText={note || undefined}
          error={Boolean(error)}
          slotProps={{
            ...params.slotProps,
            htmlInput: { ...params.slotProps.htmlInput, "aria-label": ariaLabel || label, spellCheck: false },
            input: { ...params.slotProps.input, endAdornment: <>{loading ? <CircularProgress size={16} aria-label="Loading models" /> : null}{params.slotProps.input.endAdornment}</> },
          }}
        />
      )}
    />
  );
}
