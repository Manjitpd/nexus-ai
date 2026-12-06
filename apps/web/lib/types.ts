export type EmployeeProfile = {
  id: string;
  employee_code: string;
  full_name: string;
  email: string;
  department: string;
  designation: string;
  role: "admin" | "manager" | "employee";
};

export type TokenResponse = {
  access_token: string;
  token_type: string;
  expires_in: number;
  employee: EmployeeProfile;
};

export type DemoEmployee = {
  employee_code: string;
  full_name: string;
  email: string;
  department: string;
  designation: string;
  role: EmployeeProfile["role"];
};

export type ApiErrorBody = {
  error?: {
    code?: string;
    message?: string;
  };
};
