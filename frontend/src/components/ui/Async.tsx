import type { ReactNode } from 'react';
import type { ApiState } from '../../hooks/useApi';
import { Card } from './Card';
import { ApiProblem, LoadingState, StaleRegion } from './States';

/** Enveloppe de lecture : chargement, erreur claire, « dernières valeurs connues » si le Core tombe. */
export function Async<T>({ state, children }: { state: ApiState<T>; children: (data: T) => ReactNode }) {
  if (state.data === undefined) {
    return (
      <Card>
        {state.error ? (
          <ApiProblem
            error={state.error}
            stale={false}
            updatedAt={state.updatedAt}
            onRetry={() => void state.reload()}
          />
        ) : (
          <LoadingState />
        )}
      </Card>
    );
  }
  return (
    <>
      <ApiProblem
        error={state.error}
        stale={state.stale}
        updatedAt={state.updatedAt}
        onRetry={() => void state.reload()}
      />
      <StaleRegion stale={state.stale}>{children(state.data)}</StaleRegion>
    </>
  );
}
