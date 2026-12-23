import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { ApiError, isUnavailable } from "../../api";
import { EmptyState, ErrorState, Loading, UnavailableState } from "./States";

interface Props<T> {
  query: UseQueryResult<T>;
  /** Return true when a successful response carries nothing to show. */
  isEmpty?: (data: T) => boolean;
  empty?: { title: string; hint?: string };
  what?: string;
  loadingLabel?: string;
  children: (data: T) => ReactNode;
}

/** One place that decides how loading / error / unavailable / empty / data look. */
export function QueryBoundary<T>({ query, isEmpty, empty, what, loadingLabel, children }: Props<T>) {
  if (query.isPending) return <Loading label={loadingLabel ?? (what ? `Loading ${what}` : "Loading")} />;
  if (query.isError) {
    const err = query.error;
    if (err instanceof ApiError && err.unavailable) return <UnavailableState info={err.unavailable} what={what} />;
    return (
      <ErrorState
        message={err instanceof Error ? err.message : "Unexpected error"}
        requestId={err instanceof ApiError ? err.requestId : null}
        onRetry={() => void query.refetch()}
      />
    );
  }
  const data = query.data;
  if (isUnavailable(data)) return <UnavailableState info={data} what={what} />;
  if (isEmpty?.(data)) return <EmptyState title={empty?.title ?? "Nothing to show yet"} hint={empty?.hint} />;
  return <>{children(data)}</>;
}
