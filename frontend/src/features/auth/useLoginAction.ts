import axios from "axios";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { apiClient } from "../../app/apiClient";
import { type AuthUser, useAuth } from "../../app/authContext";

export interface LoginFormValues {
  email: string;
  password: string;
}

export function useLoginAction() {
  const navigate = useNavigate();
  const { setSession } = useAuth();
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const submitLogin = async (values: LoginFormValues) => {
    setErrorMsg(null);
    setSubmitting(true);
    try {
      const { data } = await apiClient.post<{ access_token: string; user: AuthUser }>(
        "/auth/jwt/login",
        values
      );
      setSession(data.access_token, data.user);
      navigate("/", { replace: true });
    } catch (err) {
      if (axios.isAxiosError(err) && err.response?.data?.detail) {
        setErrorMsg(String(err.response.data.detail));
      } else {
        setErrorMsg("Không thể kết nối tới máy chủ. Vui lòng thử lại.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return { errorMsg, submitting, submitLogin };
}
