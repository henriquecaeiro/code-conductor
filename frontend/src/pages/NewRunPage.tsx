import { zodResolver } from "@hookform/resolvers/zod";
import {
  Alert,
  Button,
  Checkbox,
  FormControlLabel,
  Stack,
  TextField,
} from "@mui/material";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { labels } from "@/labels/pt";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { PageHero } from "@/components/figma/PageHero";
import { SurfaceCard } from "@/components/figma/SurfaceCard";
import { useCreateRun } from "@/features/runs/hooks";

const schema = z.object({
  user_request: z
    .string()
    .min(5, labels.newRun.validation.userRequestMin)
    .max(5000, labels.newRun.validation.userRequestMax),
  repository_path: z.string().min(1, labels.newRun.validation.repositoryRequired),
  max_attempts: z
    .number()
    .min(1, labels.newRun.validation.maxAttemptsMin)
    .max(10, labels.newRun.validation.maxAttemptsMax),
  autostart: z.boolean(),
});

type FormValues = z.infer<typeof schema>;

const fieldSx = {
  "& .MuiOutlinedInput-root": {
    borderRadius: `${figmaTokens.radiusMd}px`,
    bgcolor: figmaTokens.surfaceRaised,
  },
};

export function NewRunPage() {
  const navigate = useNavigate();
  const createRun = useCreateRun();

  const {
    register,
    handleSubmit,
    formState: { errors },
    watch,
    setValue,
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      user_request: "",
      repository_path: "",
      max_attempts: 3,
      autostart: true,
    },
  });

  const autostart = watch("autostart");

  const onSubmit = handleSubmit(async (values) => {
    const result = await createRun.mutateAsync({
      user_request: values.user_request,
      repository_path: values.repository_path,
      max_attempts: values.max_attempts,
      autostart: values.autostart,
    });

    navigate(`/runs/${result.run_id}`);
  });

  return (
    <Stack spacing={3} sx={{ maxWidth: 720 }}>
      <PageHero
        eyebrow="NEW SESSION"
        title={labels.newRun.title}
        showNewSession={false}
      />
      {createRun.isError ? (
        <Alert severity="error">{labels.errors.generic}</Alert>
      ) : null}
      <SurfaceCard>
        <form onSubmit={onSubmit} noValidate>
          <Stack spacing={2}>
            <TextField
              label={labels.newRun.userRequest}
              helperText={errors.user_request?.message ?? labels.newRun.userRequestHelp}
              error={Boolean(errors.user_request)}
              multiline
              minRows={4}
              fullWidth
              sx={fieldSx}
              {...register("user_request")}
            />
            <Alert severity="info" icon={false}>
              Exemplo: {labels.newRun.userRequestExample}
            </Alert>
            <TextField
              label={labels.newRun.repositoryPath}
              helperText={
                errors.repository_path?.message ?? labels.newRun.repositoryPathHelp
              }
              error={Boolean(errors.repository_path)}
              fullWidth
              sx={fieldSx}
              {...register("repository_path")}
            />
            <TextField
              label={labels.newRun.maxAttempts}
              type="number"
              error={Boolean(errors.max_attempts)}
              helperText={errors.max_attempts?.message}
              fullWidth
              sx={fieldSx}
              {...register("max_attempts", { valueAsNumber: true })}
            />
            <FormControlLabel
              control={
                <Checkbox
                  checked={autostart}
                  onChange={(event) => setValue("autostart", event.target.checked)}
                />
              }
              label={labels.newRun.autostart}
            />
            <Button
              type="submit"
              disabled={createRun.isPending}
              sx={{
                bgcolor: figmaTokens.accent,
                color: "#fff",
                borderRadius: `${figmaTokens.radiusMd}px`,
                py: 1.25,
                fontWeight: 600,
                "&:hover": { bgcolor: "#6d46e0" },
              }}
            >
              {labels.newRun.submit}
            </Button>
          </Stack>
        </form>
      </SurfaceCard>
    </Stack>
  );
}
