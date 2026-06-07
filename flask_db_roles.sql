CREATE DATABASE IF NOT EXISTS `flask_db`
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_general_ci;

USE `flask_db`;

CREATE TABLE IF NOT EXISTS `usuarios` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `nombre` varchar(50) NOT NULL,
  `apellido` varchar(50) NOT NULL,
  `celular` varchar(20) NOT NULL,
  `edad` tinyint(4) NOT NULL,
  `sexo` varchar(20) NOT NULL,
  `peso` decimal(5,1) NOT NULL,
  `altura` decimal(4,2) NOT NULL,
  `objetivo` varchar(30) NOT NULL,
  `correo` varchar(120) DEFAULT NULL,
  `clave_hash` varchar(255) DEFAULT NULL,
  `rol` enum('usuario','administrador') NOT NULL DEFAULT 'usuario',
  `creado_en` timestamp NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `idx_usuarios_correo` (`correo`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS `administradores` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `nombre` varchar(50) NOT NULL,
  `apellido` varchar(50) NOT NULL,
  `correo` varchar(120) NOT NULL,
  `clave_hash` varchar(255) NOT NULL,
  `creado_en` timestamp NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `idx_administradores_correo` (`correo`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS `registros_comida` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `usuario_id` int(11) NOT NULL,
  `creado_en` timestamp NULL DEFAULT current_timestamp(),
  `total_calorias` decimal(8,1) NOT NULL DEFAULT 0,
  `altura_estimada_cm` decimal(5,2) DEFAULT NULL,
  `alimentos` json NOT NULL,
  PRIMARY KEY (`id`),
  KEY `usuario_id` (`usuario_id`),
  CONSTRAINT `fk_registros_usuario` FOREIGN KEY (`usuario_id`) REFERENCES `usuarios` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

ALTER TABLE `usuarios`
  ADD COLUMN IF NOT EXISTS `correo` varchar(120) DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS `clave_hash` varchar(255) DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS `rol` enum('usuario','administrador') NOT NULL DEFAULT 'usuario',
  ADD COLUMN IF NOT EXISTS `creado_en` timestamp NULL DEFAULT current_timestamp();

UPDATE `usuarios`
SET `correo` = CONCAT('usuario', `id`, '@nutryzone.local')
WHERE `correo` IS NULL OR `correo` = '';

INSERT INTO `administradores`
  (`nombre`, `apellido`, `correo`, `clave_hash`)
SELECT
  'Administrador',
  'Nutryzone',
  'admin@nutryzone.com',
  'scrypt:32768:8:1$2Iiw2f9LwZqGxvQR$2daedd64a8314059070d5f9d277ca63bf13f636d8c085792a09a31e0bd5bc00ec994ce1ecb0cb8c172e668d75da8359a8ec6d2dc709dba37408f260d58665f57'
WHERE NOT EXISTS (
  SELECT 1 FROM `administradores` WHERE `correo` = 'admin@nutryzone.com'
);

DELETE FROM `usuarios`
WHERE `rol` = 'administrador' AND `correo` = 'admin@nutryzone.com';
