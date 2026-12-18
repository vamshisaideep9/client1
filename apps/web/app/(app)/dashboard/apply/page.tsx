"use client";

import * as React from "react";
import { useWorkspaceRead } from "@/lib/use-workspace-read";
import { useRouter, useSearchParams } from "next/navigation";
import { CheckCircle2, Loader2 } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { DashboardPageSkeleton } from "@/features/dashboard/dashboard-page-skeleton";
import { ApplicationInProgressNotice } from "@/features/dashboard/application-in-progress-notice";
import { DashboardHeader, DashboardPage, DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { FetchError } from "@/features/dashboard/fetch-error";
import { RecordRefBadge } from "@/features/dashboard/record-ref";
import {
  FinancialProductFormFields,
  focusFirstInvalidField,
  validateProductAnswers,
  visibleFieldKeys,
  type ProductAnswerErrors,
  type ProductAnswers,
} from "@/features/dashboard/financial-product-form";
import { useMe } from "@/features/dashboard/me-provider";
import { EXPLORE_CATEGORIES } from "@/features/dashboard/explore-categories";
import {
  createFinancialServiceEnquiry,
  createLoanApplication,
  getLoanApplications,
  getLoanTypes,
  type FinancialProduct,
} from "@/lib/loans";
import type { ApiResponse } from "@/lib/api/client";
import { answerErrorsAfterEdit, productAnswerServerErrors } from "@/lib/financial-product-answers";
import { findInProgressApplicationOfType } from "@/lib/loan-application-rules";
import { formatLastUpdated } from "@/lib/format";

type PageStatus = "loading" | "ready" | "error";

export default function ApplyPage() {
  return (
    <React.Suspense fallback={<DashboardPageSkeleton label="Loading application" />}>
      <ApplyPageContent />
    </React.Suspense>
  );
}

function ApplyPageContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const requestedProduct = searchParams.get("product");
  const requestedOffer = searchParams.get("offer");
  const { me, status: meStatus } = useMe();
  const [status, setStatus] = React.useState<PageStatus>("loading");
  const [error, setError] = React.useState<string | null>(null);
  const [errorStatus, setErrorStatus] = React.useState<number | null>(null);
  const [reloadKey, setReloadKey] = React.useState(0);
  const [products, setProducts] = React.useState<FinancialProduct[]>([]);
  const applications = useWorkspaceRead(getLoanApplications, []);
  const [productId, setProductId] = React.useState("");
  const [providerOfferId, setProviderOfferId] = React.useState<string | undefined>();
  const [answers, setAnswers] = React.useState<ProductAnswers>({});
  const [answerErrors, setAnswerErrors] = React.useState<ProductAnswerErrors>({});
  // What failed without a field of its own: a connection, a server fault, or
  // an issue about an answer the form does not show.
  const [formError, setFormError] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);
  const [submittedEnquiry, setSubmittedEnquiry] = React.useState<{ label: string; ref: string | null } | null>(
    null,
  );
  const preselectionApplied = React.useRef(false);
  // Set with new answer errors; the first invalid input is focused once they
  // render and the inputs are enabled again after a submit.
  const focusErrorsPending = React.useRef(false);

  const selectedProduct = products.find((product) => product.id === productId) ?? null;
  // One active application per loan product: only an in-progress application
  // of this same product blocks the form; other products stay open.
  const blockingApplication =
    selectedProduct?.category === "loan" && applications.data
      ? findInProgressApplicationOfType(applications.data, selectedProduct.id)
      : null;

  const retry = React.useCallback(() => {
    setStatus("loading");
    setError(null);
    setErrorStatus(null);
    setReloadKey((key) => key + 1);
  }, []);

  React.useEffect(() => {
    let active = true;
    const run = async () => {
      const typesRes = await getLoanTypes();
      if (!active) return;
      if (!typesRes.ok) {
        setError(typesRes.error);
        setErrorStatus(typesRes.status);
        setStatus("error");
        return;
      }
      setProducts(typesRes.data);
      if (!preselectionApplied.current && requestedProduct) {
        const preselected = typesRes.data.find(
          (product) => product.id === requestedProduct || product.name === requestedProduct,
        );
        if (preselected) {
          setProductId(preselected.id);
          setProviderOfferId(requestedOffer || undefined);
        }
        preselectionApplied.current = true;
      }
      setStatus("ready");
    };
    void run();
    return () => {
      active = false;
    };
  }, [reloadKey, requestedOffer, requestedProduct]);

  // No dedicated product picker anymore: a missing or invalid `?product=`
  // sends the user back to Explore to choose one instead.
  React.useEffect(() => {
    if (status === "ready" && !selectedProduct) {
      router.replace("/dashboard/explore");
    }
  }, [status, selectedProduct, router]);

  React.useEffect(() => {
    if (!focusErrorsPending.current || submitting || !selectedProduct) return;
    focusErrorsPending.current = false;
    focusFirstInvalidField(selectedProduct, answerErrors);
  }, [answerErrors, submitting, selectedProduct]);

  function changeProduct() {
    const category = selectedProduct
      ? EXPLORE_CATEGORIES.find((entry) => entry.category === selectedProduct.category)
      : undefined;
    router.push(category ? `/dashboard/explore/${category.slug}` : "/dashboard/explore");
  }

  // Each located message goes under its input; the rest stay above the submit
  // button. A conflict can replace the form with the in-progress notice, so it
  // is a toast.
  function showFailure(product: FinancialProduct, failure: Extract<ApiResponse<never>, { ok: false }>) {
    if (failure.status === 409) {
      toast.error(failure.error);
      retry();
      return;
    }
    const placed = productAnswerServerErrors(failure, visibleFieldKeys(product, answers));
    focusErrorsPending.current = true;
    setAnswerErrors(placed.fieldErrors as ProductAnswerErrors);
    setFormError(placed.formError);
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedProduct || !me || submitting) return;
    const errors = validateProductAnswers(selectedProduct, answers);
    setAnswerErrors(errors);
    setFormError("");
    if (Object.keys(errors).length > 0) {
      focusErrorsPending.current = true;
      return;
    }
    if (blockingApplication) {
      toast.error(`You already have an active ${blockingApplication.loanTypeLabel} application in progress.`);
      return;
    }

    setSubmitting(true);
    if (selectedProduct.category !== "loan") {
      const result = await createFinancialServiceEnquiry({
        productId: selectedProduct.id,
        formVersion: selectedProduct.form_version,
        answers,
        providerOfferId,
      });
      setSubmitting(false);
      if (!result.ok) {
        showFailure(selectedProduct, result);
        return;
      }
      setSubmittedEnquiry({ label: selectedProduct.label, ref: result.data.enquiry_ref ?? null });
      setAnswers({});
      toast.success("Enquiry submitted", {
        description: "A representative will contact you about the next steps.",
      });
      return;
    }

    const result = await createLoanApplication({
      productId: selectedProduct.id,
      formVersion: selectedProduct.form_version,
      answers,
      providerOfferId,
    });
    if (!result.ok) {
      setSubmitting(false);
      // A same-product application may have started elsewhere: reread it so
      // the in-progress notice replaces the form.
      if (result.status === 409) void applications.retry();
      showFailure(selectedProduct, result);
      return;
    }

    toast.success("Application submitted", {
      description: "We'll be in touch about the next steps.",
    });
    router.push(`/dashboard/loans/${result.data.id}`);
  }

  if (status === "loading" || meStatus === "loading" || (selectedProduct?.category === "loan" && applications.status === "loading")) {
    return (
      <DashboardPage>
        <Skeleton className="h-9 w-2/3" />
        <Skeleton className="h-72 rounded-xl" />
      </DashboardPage>
    );
  }

  if (selectedProduct?.category === "loan" && applications.status === "error") {
    return <DashboardPage><FetchError status={applications.errorStatus} message={applications.error} onRetry={applications.retry} /></DashboardPage>;
  }

  if (status === "error") {
    return (
      <DashboardPage>
        <FetchError status={errorStatus} message={error} onRetry={retry} />
      </DashboardPage>
    );
  }

  if (!selectedProduct) {
    // Redirecting to Explore (see the effect above) -- render the same
    // loading shell so nothing empty or broken flashes in the meantime.
    return (
      <DashboardPage>
        <Skeleton className="h-9 w-2/3" />
        <Skeleton className="h-72 rounded-xl" />
      </DashboardPage>
    );
  }

  return (
    <DashboardPage>
      <DashboardHeader
        title="Apply for a financial product"
        description="Choose a product and complete the questions configured for it."
      />

      {submittedEnquiry ? (
        <div className="rounded-2xl border border-success/35 bg-success/5 p-6">
          <div className="flex items-start gap-3">
            <CheckCircle2 className="mt-0.5 h-5 w-5 text-success" aria-hidden="true" />
            <div>
              <h2 className="font-semibold text-text-primary">{submittedEnquiry.label} enquiry submitted</h2>
              {submittedEnquiry.ref ? (
                <div className="mt-2">
                  <RecordRefBadge value={submittedEnquiry.ref} name="enquiry reference" />
                </div>
              ) : null}
              <p className="mt-1 text-sm text-text-secondary">
                A representative will contact you. You can submit another card or insurance enquiry
                if needed.
              </p>
            </div>
          </div>
        </div>
      ) : null}

      {me ? (
        <DashboardPanel
          title={selectedProduct.label}
          description={
            blockingApplication
              ? "You already have an application for this product in progress."
              : selectedProduct.category === "loan"
                ? "Complete the application details below."
                : "Complete the enquiry details below. This request does not enter the loan sanction or disbursal workflow."
          }
          action={
            <button
              type="button"
              onClick={changeProduct}
              disabled={submitting}
              className="text-sm font-medium text-brand-link underline-offset-2 hover:underline disabled:cursor-not-allowed disabled:opacity-50"
            >
              Change product
            </button>
          }
        >
          {blockingApplication ? (
            <ApplicationInProgressNotice application={blockingApplication} onChooseAnother={changeProduct} />
          ) : (
            <form onSubmit={handleSubmit} noValidate className="grid gap-8">
              {providerOfferId ? (
                <div className="rounded-xl border border-brand-cta/30 bg-brand-cta-tint p-4 text-sm text-text-secondary">
                  <p className="font-medium text-text-primary">Provider option selected</p>
                  <p className="mt-1">
                    We will retain this as your non-binding preference. Final terms and approval
                    remain subject to provider review; staff assignment is handled separately.
                  </p>
                </div>
              ) : null}
              <p className="text-xs text-text-secondary">
                Form version {selectedProduct.form_version} · {formatLastUpdated(selectedProduct.last_updated_at)}
              </p>
              <FinancialProductFormFields
                product={selectedProduct}
                fullName={`${me.firstName} ${me.lastName}`.trim()}
                mobile={me.mobile}
                answers={answers}
                errors={answerErrors}
                onAnswersChange={(nextAnswers) => {
                  setAnswers(nextAnswers);
                  setAnswerErrors((currentErrors) =>
                    answerErrorsAfterEdit(
                      currentErrors,
                      answers,
                      nextAnswers,
                      visibleFieldKeys(selectedProduct, nextAnswers),
                    ),
                  );
                }}
                disabled={submitting}
              />

              <div className="grid gap-2">
                {formError ? (
                  <p role="alert" className="text-sm text-destructive">
                    {formError}
                  </p>
                ) : null}
                <Button type="submit" disabled={submitting} className="h-12 bg-brand-cta text-base text-white hover:bg-brand-cta-hover focus-visible:ring-ring">
                  {submitting ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                  {submitting
                    ? "Submitting…"
                    : selectedProduct.category === "loan"
                      ? "Submit application"
                      : "Submit enquiry"}
                </Button>
              </div>
            </form>
          )}
        </DashboardPanel>
      ) : null}
    </DashboardPage>
  );
}
