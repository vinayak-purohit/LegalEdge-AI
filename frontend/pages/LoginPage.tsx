import React from 'react';
import MinimalAuthPage from '../components/ui/minimal-auth-page';

const LoginPage: React.FC = () => {
  const handleLogin = (email: string) => {
    console.log('Logged in with email:', email);
  };

  return <MinimalAuthPage onLogin={handleLogin} />;
};

export default LoginPage;